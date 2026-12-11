"""Settings, read from the .env file next to run.py.

No API key lives in the code. .env.example holds the placeholders; the real
values go in your own .env, which .gitignore keeps out of any repo.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
ENV_PATH = BASE_DIR / ".env"

# Default model per judge provider. Override with JUDGE_MODEL in .env.
# Gemini is the default because it has a free tier. gemini-3.1-flash-lite is a
# stable model code (checked against ai.google.dev/gemini-api/docs/models).
DEFAULT_MODELS = {
    "gemini": "gemini-3.1-flash-lite",
    "anthropic": "claude-3-5-sonnet-latest",
    "openai": "gpt-4o-mini",
    "mock": "keyword-heuristic",
}

PROVIDERS = tuple(DEFAULT_MODELS)


def load_env_file(path: Path = ENV_PATH) -> None:
    """Read KEY=VALUE lines into os.environ.

    python-dotenv is in requirements.txt, but this tiny reader keeps the app
    working even if someone forgets to install it. Existing environment
    variables win, so `set ANTHROPIC_API_KEY=...` still works.
    """
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(path, override=False)
        return
    except Exception:
        pass

    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def _as_bool(value: str, default: bool) -> bool:
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def _as_float(value: str, default: float) -> float:
    try:
        return float(str(value).strip())
    except (TypeError, ValueError):
        return default


@dataclass
class Settings:
    judge_provider: str = "gemini"
    judge_model: str = ""
    gemini_api_key: str = ""
    anthropic_api_key: str = ""
    openai_api_key: str = ""
    headless: bool = True
    reply_timeout_seconds: float = 60.0
    reply_settle_seconds: float = 2.5
    browser_channel: str = ""
    browser_args: tuple[str, ...] = ()
    chat_input_selector: str = ""
    chat_send_selector: str = ""
    chat_message_selector: str = ""
    reports_dir: Path = field(default_factory=lambda: BASE_DIR / "reports")

    def model_for(self, provider: str) -> str:
        if self.judge_model:
            return self.judge_model
        return DEFAULT_MODELS.get(provider, "")

    def api_key_for(self, provider: str) -> str:
        return {
            "gemini": self.gemini_api_key,
            "anthropic": self.anthropic_api_key,
            "openai": self.openai_api_key,
        }.get(provider, "")

    def has_key_for(self, provider: str) -> bool:
        """True when the provider is usable without asking for anything."""
        if provider == "mock":
            return True
        key = self.api_key_for(provider).strip()
        if not key:
            return False
        # Catch a copied-but-not-edited .env.example placeholder.
        upper = key.upper()
        return "REPLACE_ME" not in upper and not upper.startswith("YOUR_")


def load_settings() -> Settings:
    load_env_file()
    reports = os.getenv("REPORTS_DIR", "reports").strip() or "reports"
    reports_path = Path(reports)
    if not reports_path.is_absolute():
        reports_path = BASE_DIR / reports_path

    provider = os.getenv("JUDGE_PROVIDER", "gemini").strip().lower()
    if provider not in PROVIDERS:
        provider = "gemini"

    # Gemini keys come in two shapes: newer ones start with "AQ.", older ones
    # with "AIza". Both are accepted; GOOGLE_API_KEY still works as an alias.
    gemini_key = (
        os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
    ).strip()

    return Settings(
        judge_provider=provider,
        judge_model=os.getenv("JUDGE_MODEL", "").strip(),
        gemini_api_key=gemini_key,
        anthropic_api_key=os.getenv("ANTHROPIC_API_KEY", "").strip(),
        openai_api_key=os.getenv("OPENAI_API_KEY", "").strip(),
        headless=_as_bool(os.getenv("BROWSER_HEADLESS", "true"), True),
        reply_timeout_seconds=_as_float(os.getenv("REPLY_TIMEOUT_SECONDS", "60"), 60.0),
        reply_settle_seconds=_as_float(os.getenv("REPLY_SETTLE_SECONDS", "2.5"), 2.5),
        browser_channel=os.getenv("BROWSER_CHANNEL", "").strip(),
        browser_args=tuple(
            part.strip()
            for part in os.getenv("BROWSER_ARGS", "").split(",")
            if part.strip()
        ),
        chat_input_selector=os.getenv("CHAT_INPUT_SELECTOR", "").strip(),
        chat_send_selector=os.getenv("CHAT_SEND_SELECTOR", "").strip(),
        chat_message_selector=os.getenv("CHAT_MESSAGE_SELECTOR", "").strip(),
        reports_dir=reports_path,
    )
