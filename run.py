"""Entry point: starts the web app.

    python run.py
    -> http://127.0.0.1:5000
"""

from __future__ import annotations

import os
import sys
import webbrowser

from app.mockchat import bp as mockchat_bp
from app.web import create_app


def main() -> int:
    host = os.getenv("HOST", "127.0.0.1")
    port = int(os.getenv("PORT", "5000"))

    app = create_app()
    app.register_blueprint(mockchat_bp)
    url = f"http://{host}:{port}"

    print("")
    print("  AI Safety Probe is running.")
    print(f"  Open: {url}")
    print("  Stop it with Ctrl+C")
    print("")

    if os.getenv("OPEN_BROWSER", "true").strip().lower() in {"1", "true", "yes", "on"}:
        try:
            webbrowser.open(url)
        except Exception:
            pass

    app.run(host=host, port=port, debug=False, use_reloader=False, threaded=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
