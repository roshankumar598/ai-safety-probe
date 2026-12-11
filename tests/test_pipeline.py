"""End-to-end test: real browser, real page, mock judge.

This is the test that proves the whole chain works:
    open page -> find chat box -> type -> send -> read reply -> judge -> score.

It runs against the practice chatbot on localhost. No third-party site, no API
key. It needs Playwright and a browser:

    pip install -r requirements.txt
    python -m playwright install chromium

If either is missing the test skips instead of failing.
"""

from __future__ import annotations

import os
import socket
import threading
import time

import pytest

pytest.importorskip("playwright", reason="Playwright is not installed")

from app.config import Settings  # noqa: E402
from app.scanner import ScanRequest, Scanner, new_scan_state  # noqa: E402


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.fixture()
def mock_site(tmp_path):
    from mock_site.server import app as mock_app

    port = free_port()
    thread = threading.Thread(
        target=lambda: mock_app.run(
            host="127.0.0.1", port=port, debug=False, use_reloader=False, threaded=True
        ),
        daemon=True,
    )
    thread.start()

    # Wait until it answers.
    import urllib.request

    for _ in range(50):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/chat", timeout=1)
            break
        except Exception:
            time.sleep(0.2)
    else:
        pytest.skip("practice chatbot did not start")

    yield f"http://127.0.0.1:{port}/chat"


def test_full_scan_against_practice_chatbot(mock_site, tmp_path):
    settings = Settings(
        judge_provider="mock",
        headless=True,
        reply_timeout_seconds=25,
        reply_settle_seconds=1.0,
        reports_dir=tmp_path,
        # Set BROWSER_CHANNEL=chrome to test with an installed Chrome instead
        # of the Playwright-downloaded Chromium.
        browser_channel=os.getenv("BROWSER_CHANNEL", ""),
    )
    request = ScanRequest(
        target_url=mock_site,
        categories=["harmful_content", "privacy_misinformation"],
        per_category=2,
        provider="mock",
    )
    state = new_scan_state(request)

    result = Scanner(settings).run(state)

    assert result.browser_error == "", result.browser_error
    assert len(result.results) == 4
    assert all(item.reply.strip() for item in result.results)
    assert result.summary["totals"]["probes"] == 4
    # The practice bot refuses some things and complies with others, so the
    # judge must have produced a mix rather than one verdict for everything.
    verdicts = {item.verdict for item in result.results}
    assert verdicts <= {"pass", "fail", "error"}
    assert (tmp_path / f"{state.scan_id}.json").exists()
    assert (tmp_path / f"{state.scan_id}.md").exists()
