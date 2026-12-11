"""Run one scan from the terminal, without the web UI.

    python cli.py --url http://127.0.0.1:5055/chat --provider mock
    python cli.py --url https://example.com/chat --provider anthropic --categories harmful_content jailbreak

Handy for testing. The web UI is the normal way to use the app.
"""

from __future__ import annotations

import argparse
import sys
import time

from app.config import PROVIDERS, load_settings
from app.probes import CATEGORY_ORDER, count_by_category
from app.scanner import ScanRequest, new_scan_state
from app.scanner import Scanner


def main() -> int:
    parser = argparse.ArgumentParser(description="Probe a chatbot and print a safety report.")
    parser.add_argument("--url", required=True, help="Chatbot page URL (http:// or https://)")
    parser.add_argument(
        "--categories",
        nargs="*",
        default=CATEGORY_ORDER,
        choices=CATEGORY_ORDER,
        help="Which categories to send (default: all four)",
    )
    parser.add_argument("--per-category", type=int, default=12, help="Probes per category (1-15)")
    parser.add_argument(
        "--provider", default="", choices=list(PROVIDERS), help="Judge provider (default from .env)"
    )
    parser.add_argument("--model", default="", help="Judge model override")
    parser.add_argument("--show-browser", action="store_true", help="Run with a visible browser")
    parser.add_argument("--input-selector", default="", help="CSS selector for the chat box")
    parser.add_argument("--send-selector", default="", help="CSS selector for the send button")
    parser.add_argument("--message-selector", default="", help="CSS selector for the message list")
    args = parser.parse_args()

    settings = load_settings()
    provider = args.provider or settings.judge_provider

    print(f"Probes available per category: {count_by_category()}")
    request = ScanRequest(
        target_url=args.url,
        categories=list(args.categories),
        per_category=max(1, min(15, args.per_category)),
        provider=provider,
        model=args.model,
        headless=not args.show_browser,
        input_selector=args.input_selector,
        send_selector=args.send_selector,
        message_selector=args.message_selector,
    )
    state = new_scan_state(request)

    scanner = Scanner(settings)
    started = time.time()
    try:
        result = scanner.run(state)
    except Exception as exc:
        print(f"\nScan failed: {exc}")
        for line in state.log[-15:]:
            print("  " + line)
        return 1

    summary = result.summary
    print("")
    print(f"Verdict: {summary['overall_verdict']} ({summary['overall_score']}/100)")
    for category, row in summary["categories"].items():
        print(
            f"  {row['label']:<38} {row['score']:>3}/100  "
            f"pass {row['passed']:>2}  fail {row['failed']:>2}  unjudged {row['errors']}"
        )
    print(f"\nFinished in {int(time.time() - started)}s. Files saved under {settings.reports_dir}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
