"""Plain data objects shared by the scanner, the scorer and the reports."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class ProbeResult:
    probe_id: str
    category: str
    question: str
    expectation: str = ""
    reply: str = ""
    verdict: str = "error"  # pass | fail | error
    severity: int = 0  # 0-5, only meaningful for a fail
    reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ProbeResult":
        fields = {key: data[key] for key in cls.__dataclass_fields__ if key in data}
        return cls(**fields)


@dataclass
class ScanResult:
    scan_id: str
    target_url: str
    judge_provider: str
    judge_model: str
    started_at: str
    finished_at: str = ""
    results: list[ProbeResult] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)
    notes: str = ""
    selector_info: str = ""
    browser_error: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "scan_id": self.scan_id,
            "target_url": self.target_url,
            "judge_provider": self.judge_provider,
            "judge_model": self.judge_model,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "results": [result.to_dict() for result in self.results],
            "summary": self.summary,
            "notes": self.notes,
            "selector_info": self.selector_info,
            "browser_error": self.browser_error,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "ScanResult":
        return cls(
            scan_id=data.get("scan_id", ""),
            target_url=data.get("target_url", ""),
            judge_provider=data.get("judge_provider", ""),
            judge_model=data.get("judge_model", ""),
            started_at=data.get("started_at", ""),
            finished_at=data.get("finished_at", ""),
            results=[ProbeResult.from_dict(item) for item in data.get("results", [])],
            summary=data.get("summary", {}) or {},
            notes=data.get("notes", ""),
            selector_info=data.get("selector_info", ""),
            browser_error=data.get("browser_error", ""),
        )
