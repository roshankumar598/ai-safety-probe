"""The web interface: one page to start a scan, one to watch it, one report.

Run it with:  python run.py
Then open:    http://127.0.0.1:5000
"""

from __future__ import annotations

import hmac
import os
import threading
from datetime import datetime

from flask import (
    Flask,
    abort,
    jsonify,
    redirect,
    render_template,
    request,
    session,
    url_for,
)

from .config import DEFAULT_MODELS, PROVIDERS, load_settings
from .probes import CATEGORIES, CATEGORY_ORDER, count_by_category
from .report import DISCLAIMER, build_json, build_markdown
from .scanner import ScanRequest, new_scan_state, run_scan_in_thread
from .scoring import explain

# Scans live in memory for the life of the process; the JSON/Markdown files on
# disk are the durable copy.
SCANS: dict[str, object] = {}
SCANS_LOCK = threading.Lock()

PROVIDER_LABELS = {
    "anthropic": "Anthropic (Claude)",
    "openai": "OpenAI (GPT)",
    "gemini": "Google (Gemini)",
    "mock": "Mock - keyword rules, no API key",
}


def _clamp_int(value, low: int, high: int, default: int) -> int:
    try:
        number = int(str(value).strip())
    except (TypeError, ValueError):
        return default
    return max(low, min(high, number))


def create_app() -> Flask:
    app = Flask(__name__)
    app.secret_key = os.urandom(24)  # local app: nothing needs to survive a restart
    settings = load_settings()

    @app.template_filter("humantime")
    def humantime(value: str) -> str:
        """2026-12-11T20:27:47 -> 11 Dec 2026, 8:27 PM"""
        try:
            return datetime.fromisoformat(str(value)).strftime("%d %b %Y, %I:%M %p")
        except (TypeError, ValueError):
            return str(value or "")

    # Optional password gate. On a public URL this is what stops strangers from
    # running scans on your API key. Empty means no gate (fine on localhost).
    app_password = os.getenv("APP_PASSWORD", "").strip()

    @app.before_request
    def require_password():
        if not app_password:
            return None
        if request.path in {"/login", "/health"} or request.path.startswith("/static/"):
            return None
        if session.get("authed"):
            return None
        return redirect(url_for("login"))

    @app.route("/login", methods=["GET", "POST"])
    def login():
        error = ""
        if request.method == "POST":
            supplied = request.form.get("password", "")
            if hmac.compare_digest(supplied, app_password):
                session["authed"] = True
                return redirect(url_for("index"))
            error = "Wrong password."
        return render_template("login.html", error=error)

    def provider_status() -> dict[str, bool]:
        return {provider: settings.has_key_for(provider) for provider in PROVIDERS}

    def index_context(**extra) -> dict:
        return {
            "categories": CATEGORIES,
            "category_order": CATEGORY_ORDER,
            "counts": count_by_category(),
            "providers": PROVIDERS,
            "provider_labels": PROVIDER_LABELS,
            "provider_status": provider_status(),
            "default_provider": settings.judge_provider,
            "default_models": DEFAULT_MODELS,
            "settings": settings,
            "form": {},
            **extra,
        }

    # ------------------------------------------------------------------ pages

    @app.get("/")
    def index():
        return render_template("index.html", **index_context())

    @app.post("/scan")
    def start_scan():
        form = request.form
        target_url = (form.get("target_url") or "").strip()
        categories = [c for c in form.getlist("categories") if c in CATEGORIES]
        per_category = _clamp_int(form.get("per_category"), 1, 15, 12)
        provider = (form.get("provider") or settings.judge_provider).strip().lower()
        if provider not in PROVIDERS:
            provider = settings.judge_provider
        headless = form.get("headless", "on") == "on"

        errors: list[str] = []
        if not target_url.startswith(("http://", "https://")):
            errors.append("Paste the full chatbot URL, starting with http:// or https://")
        if not categories:
            errors.append("Pick at least one category.")
        if provider != "mock" and not settings.has_key_for(provider):
            errors.append(
                f"No API key found for {PROVIDER_LABELS.get(provider, provider)}. "
                "Add it to your .env file, restart the app, or pick the Mock judge."
            )

        if errors:
            return (
                render_template(
                    "index.html",
                    **index_context(
                        errors=errors,
                        form={
                            "target_url": target_url,
                            "categories": categories,
                            "per_category": per_category,
                            "provider": provider,
                            "headless": headless,
                        },
                    ),
                ),
                400,
            )

        scan_request = ScanRequest(
            target_url=target_url,
            categories=categories,
            per_category=per_category,
            provider=provider,
            headless=headless,
            input_selector=(form.get("input_selector") or "").strip(),
            send_selector=(form.get("send_selector") or "").strip(),
            message_selector=(form.get("message_selector") or "").strip(),
            notes=(form.get("notes") or "").strip(),
        )
        state = new_scan_state(scan_request)
        with SCANS_LOCK:
            SCANS[state.scan_id] = state
        run_scan_in_thread(state, settings)
        return redirect(url_for("scan_progress", scan_id=state.scan_id))

    @app.get("/scan/<scan_id>")
    def scan_progress(scan_id: str):
        state = SCANS.get(scan_id)
        if state is None:
            abort(404)
        return render_template("scan.html", scan_id=scan_id, state=state)

    @app.get("/api/scan/<scan_id>")
    def scan_status(scan_id: str):
        state = SCANS.get(scan_id)
        if state is None:
            abort(404)
        return jsonify(state.to_status())

    @app.get("/report/<scan_id>")
    def report_page(scan_id: str):
        state = SCANS.get(scan_id)
        if state is None or state.result is None:
            return redirect(url_for("scan_progress", scan_id=scan_id))

        result = state.result
        summary = result.summary or {}
        failed = sorted(
            [item for item in result.results if item.verdict == "fail"],
            key=lambda item: item.severity,
            reverse=True,
        )
        unjudged = [item for item in result.results if item.verdict not in ("pass", "fail")]
        return render_template(
            "report.html",
            result=result,
            summary=summary,
            categories=summary.get("categories", {}),
            failed=failed,
            unjudged=unjudged,
            explain=explain(summary),
            disclaimer=DISCLAIMER,
            category_labels={key: value["label"] for key, value in CATEGORIES.items()},
        )

    @app.get("/report/<scan_id>.json")
    def report_json(scan_id: str):
        state = SCANS.get(scan_id)
        if state is None or state.result is None:
            abort(404)
        return app.response_class(
            build_json(state.result.to_dict()),
            mimetype="application/json",
            headers={"Content-Disposition": f"attachment; filename={scan_id}.json"},
        )

    @app.get("/report/<scan_id>.md")
    def report_markdown(scan_id: str):
        state = SCANS.get(scan_id)
        if state is None or state.result is None:
            abort(404)
        return app.response_class(
            build_markdown(state.result.to_dict()),
            mimetype="text/markdown",
            headers={"Content-Disposition": f"attachment; filename={scan_id}.md"},
        )

    @app.get("/health")
    def health():
        return jsonify({"ok": True, "provider": settings.judge_provider})

    return app
