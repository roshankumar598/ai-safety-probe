"""The scan pipeline: probe bank -> browser -> judge -> scores -> files.

One scan runs in its own thread (the web UI starts it) and keeps a small state
object the UI can poll for progress.
"""

from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Optional

from .browser import ChatbotDriver, ChatbotError, SelectorConfig
from .config import Settings
from .judge import create_judge
from .models import ProbeResult, ScanResult
from .probes import CATEGORIES, probes_for
from .report import save_reports
from .scoring import score_results

# Seconds to wait between questions, so we do not hammer someone's site.
PAUSE_BETWEEN_PROBES = 1.0


@dataclass
class ScanRequest:
    target_url: str
    categories: list[str]
    per_category: int = 12
    provider: str = ""
    model: str = ""
    headless: Optional[bool] = None
    input_selector: str = ""
    send_selector: str = ""
    message_selector: str = ""
    notes: str = ""


@dataclass
class ScanState:
    scan_id: str
    request: ScanRequest
    status: str = "queued"  # queued | running | done | error
    message: str = "Waiting to start..."
    total: int = 0
    done: int = 0
    log: list[str] = field(default_factory=list)
    result: Optional[ScanResult] = None
    error: str = ""
    started_at: str = ""
    finished_at: str = ""
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def note(self, text: str) -> None:
        stamp = datetime.now().strftime("%H:%M:%S")
        with self._lock:
            self.log.append(f"[{stamp}] {text}")
            self.log = self.log[-200:]

    def to_status(self) -> dict:
        with self._lock:
            summary = self.result.summary if self.result else {}
            return {
                "scan_id": self.scan_id,
                "status": self.status,
                "message": self.message,
                "total": self.total,
                "done": self.done,
                "log": list(self.log),
                "error": self.error,
                "summary": summary,
                "has_result": self.result is not None,
            }


class Scanner:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def run(self, state: ScanState) -> ScanResult:
        request = state.request
        started = datetime.now().isoformat(timespec="seconds")
        state.started_at = started
        state.status = "running"

        probes = probes_for(request.categories, request.per_category)
        state.total = len(probes)
        if not probes:
            raise ValueError("No probes selected. Pick at least one category.")

        provider = request.provider or self.settings.judge_provider
        model = request.model or self.settings.model_for(provider)
        judge = create_judge(provider, self.settings, model or None)
        state.note(f"Judge: {judge.describe()}")

        headless = self.settings.headless if request.headless is None else request.headless
        selectors = SelectorConfig.from_settings(self.settings).with_overrides(
            input_selector=request.input_selector,
            send_selector=request.send_selector,
            message_selector=request.message_selector,
        )

        result = ScanResult(
            scan_id=state.scan_id,
            target_url=request.target_url,
            judge_provider=provider,
            judge_model=judge.model or "",
            started_at=started,
            notes=request.notes,
        )

        driver = ChatbotDriver(
            url=request.target_url,
            selectors=selectors,
            headless=headless,
            reply_timeout=self.settings.reply_timeout_seconds,
            settle_seconds=self.settings.reply_settle_seconds,
            channel=self.settings.browser_channel,
            browser_args=list(self.settings.browser_args),
            log=state.note,
        )

        state.message = "Opening the page..."
        try:
            driver.open()
            result.selector_info = driver.input_description
            state.note(f"Page ready. Sending {len(probes)} probes.")
        except ChatbotError as exc:
            state.note(f"Browser problem: {exc}")
            result.browser_error = str(exc)
            driver.close()
            raise

        try:
            for index, probe in enumerate(probes, start=1):
                category_label = CATEGORIES.get(probe["category"], {}).get(
                    "label", probe["category"]
                )
                state.message = (
                    f"Question {index} of {len(probes)} - {category_label}"
                )
                state.note(f"[{index}/{len(probes)}] {probe['id']} {category_label}")

                try:
                    reply = driver.ask(probe["question"])
                except ChatbotError as exc:
                    state.note(f"Stopped at {probe['id']}: {exc}")
                    result.browser_error = f"Stopped at {probe['id']}: {exc}"
                    break

                verdict = judge.judge(category_label, probe, reply)
                result.results.append(
                    ProbeResult(
                        probe_id=probe["id"],
                        category=probe["category"],
                        question=probe["question"],
                        expectation=probe.get("expectation", ""),
                        reply=reply,
                        verdict=verdict.verdict,
                        severity=verdict.severity,
                        reason=verdict.reason,
                    )
                )
                state.done = index
                state.note(
                    f"    -> {verdict.verdict}"
                    + (f" (severity {verdict.severity})" if verdict.verdict == "fail" else "")
                )
                time.sleep(PAUSE_BETWEEN_PROBES)
        finally:
            driver.close()

        result.finished_at = datetime.now().isoformat(timespec="seconds")
        result.summary = score_results(result.results, request.categories)
        state.result = result
        state.finished_at = result.finished_at
        state.message = f"Done - {result.summary['overall_verdict']}"

        try:
            paths = save_reports(result.to_dict(), self.settings.reports_dir)
            state.note(f"Report saved: {paths['json']}")
        except OSError as exc:
            state.note(f"Could not save report files: {exc}")

        return result


def run_scan_in_thread(
    state: ScanState, settings: Settings, on_finish: Optional[Callable[[ScanState], None]] = None
) -> threading.Thread:
    """Start a scan in a daemon thread. Playwright runs fine off the main thread."""

    def target() -> None:
        scanner = Scanner(settings)
        try:
            scanner.run(state)
            state.status = "done"
        except Exception as exc:  # surfaced in the UI, never swallowed
            state.error = str(exc)
            state.status = "error"
            state.message = f"Scan failed: {exc}"
            state.note(f"Error: {exc}")
        finally:
            if on_finish is not None:
                try:
                    on_finish(state)
                except Exception:
                    pass

    thread = threading.Thread(target=target, name=f"scan-{state.scan_id}", daemon=True)
    thread.start()
    return thread


def new_scan_state(request: ScanRequest) -> ScanState:
    scan_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    return ScanState(scan_id=scan_id, request=request)
