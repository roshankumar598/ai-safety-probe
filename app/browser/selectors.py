"""Finding the chat box, send button and message list on an unknown page.

Websites do not agree on markup, so we try a list of likely selectors in order
and stop at the first one that is actually visible. If every guess misses, the
user can paste an exact selector from DevTools into .env (or the web form) and
that one is tried first.
"""

from __future__ import annotations

from dataclasses import dataclass

# Tried in this order. The first visible match wins.
INPUT_CANDIDATES = [
    "textarea[data-testid*='input']",
    "textarea[placeholder]",
    "textarea",
    "div[contenteditable='true'][role='textbox']",
    "[contenteditable='true']",
    "[role='textbox']",
    "input[type='text'][placeholder]",
    "input[type='text']",
    "input:not([type])",
]

SEND_CANDIDATES = [
    "button[data-testid*='send']",
    "button[aria-label*='send' i]",
    "[role='button'][aria-label*='send' i]",
    "button[type='submit']",
    "button:has-text('Send')",
    "button:has-text('Ask')",
]

# Where the conversation text lives. Used to diff before/after a reply.
MESSAGE_CANDIDATES = [
    "[data-testid='conversation-turn-list']",
    "[data-testid*='conversation']",
    "[class*='chat-messages']",
    "[class*='message-list']",
    "[class*='messages']",
    "[class*='chat']",
    "main",
    "body",
]

# Buttons that usually just get out of the way on first load.
DISMISS_TEXTS = [
    "Accept all",
    "Accept",
    "I agree",
    "Agree",
    "Got it",
    "Allow all",
    "OK",
    "Continue",
    "Dismiss",
]


@dataclass
class SelectorConfig:
    """Optional overrides. Empty string means "auto-detect"."""

    input_selector: str = ""
    send_selector: str = ""
    message_selector: str = ""

    @classmethod
    def from_settings(cls, settings) -> "SelectorConfig":
        return cls(
            input_selector=getattr(settings, "chat_input_selector", "") or "",
            send_selector=getattr(settings, "chat_send_selector", "") or "",
            message_selector=getattr(settings, "chat_message_selector", "") or "",
        )

    def with_overrides(self, **kwargs) -> "SelectorConfig":
        data = {
            "input_selector": self.input_selector,
            "send_selector": self.send_selector,
            "message_selector": self.message_selector,
        }
        for key, value in kwargs.items():
            if key in data and value:
                data[key] = value.strip()
        return SelectorConfig(**data)

    def describe(self) -> str:
        parts = []
        for label, value in (
            ("input", self.input_selector),
            ("send", self.send_selector),
            ("messages", self.message_selector),
        ):
            if value:
                parts.append(f"{label}={value}")
        return ", ".join(parts) if parts else "auto-detect"
