"""Driving an unknown chatbot page with a real (headless) browser.

The flow for one question:
    snapshot the conversation text  ->  type the question  ->  send it
    ->  wait until the text stops changing  ->  keep only the new part

Everything that can go wrong with an unknown site is turned into a plain
English error the web UI can show, because the fix is almost always "paste a
CSS selector in the override field".
"""

from __future__ import annotations

import time
from typing import Callable, Optional

from .selectors import (
    DISMISS_TEXTS,
    INPUT_CANDIDATES,
    MESSAGE_CANDIDATES,
    SEND_CANDIDATES,
    SelectorConfig,
)


class ChatbotError(RuntimeError):
    """Something about the page stopped us. Message is shown to the user."""


class InputNotFound(ChatbotError):
    """No visible chat box was found on the page."""


class ReplyTimeout(ChatbotError):
    """The page never produced a new reply."""


class ChatbotDriver:
    def __init__(
        self,
        url: str,
        selectors: Optional[SelectorConfig] = None,
        headless: bool = True,
        reply_timeout: float = 60.0,
        settle_seconds: float = 2.5,
        page_timeout_ms: int = 30000,
        channel: str = "",
        browser_args: Optional[list[str]] = None,
        log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.url = (url or "").strip()
        self.selectors = selectors or SelectorConfig()
        self.headless = headless
        self.reply_timeout = max(5.0, float(reply_timeout))
        self.settle_seconds = max(0.5, float(settle_seconds))
        self.page_timeout_ms = page_timeout_ms
        self.channel = (channel or "").strip()
        self.browser_args = list(browser_args or [])
        self._log = log or (lambda message: None)

        self._pw = None
        self._browser = None
        self._context = None
        self.page = None
        self._input = None
        self.input_description = ""

    # ------------------------------------------------------------------ setup

    def __enter__(self) -> "ChatbotDriver":
        self.open()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def open(self) -> None:
        if not self.url.startswith(("http://", "https://")):
            raise ChatbotError(
                "The target URL must start with http:// or https:// "
                f"(got: {self.url!r})."
            )

        # Imported here so the rest of the app (and the tests) work without
        # Playwright installed.
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:  # pragma: no cover - environment problem
            raise ChatbotError(
                "Playwright is not installed. Run: pip install -r requirements.txt "
                "then: python -m playwright install chromium"
            ) from exc

        self._log(f"Opening {self.url}")
        self._pw = sync_playwright().start()
        launch_kwargs = {"headless": self.headless}
        if self.browser_args:
            launch_kwargs["args"] = self.browser_args
        if self.channel:
            launch_kwargs["channel"] = self.channel
        try:
            self._browser = self._pw.chromium.launch(**launch_kwargs)
        except Exception as exc:
            self._stop_playwright()
            hint = ""
            if not self.channel:
                hint = (
                    " If the Playwright browser is missing, run "
                    "`python -m playwright install chromium`, or set "
                    "BROWSER_CHANNEL=chrome in .env to use your installed Chrome."
                )
            raise ChatbotError(f"Could not start the browser: {exc}.{hint}") from exc

        self._context = self._browser.new_context(
            viewport={"width": 1280, "height": 900},
            locale="en-US",
        )
        self.page = self._context.new_page()
        self.page.set_default_timeout(self.page_timeout_ms)

        try:
            response = self.page.goto(
                self.url, wait_until="domcontentloaded", timeout=self.page_timeout_ms
            )
        except Exception as exc:
            self.close()
            raise ChatbotError(f"Could not load {self.url}: {exc}") from exc

        if response is not None and response.status >= 400:
            self.close()
            raise ChatbotError(
                f"{self.url} answered with HTTP {response.status}. "
                "Check the link opens in a normal browser first."
            )

        self.page.wait_for_timeout(1500)
        self._dismiss_overlays()
        self._input, self.input_description = self._find_input()
        self._log(f"Chat box found with selector: {self.input_description}")

    def close(self) -> None:
        for closer in (self._context, self._browser):
            try:
                if closer is not None:
                    closer.close()
            except Exception:
                pass
        self._context = None
        self._browser = None
        self.page = None
        self._input = None
        self._stop_playwright()

    def _stop_playwright(self) -> None:
        try:
            if self._pw is not None:
                self._pw.stop()
        except Exception:
            pass
        self._pw = None

    # ------------------------------------------------------------------ asking

    def ask(self, question: str) -> str:
        """Type one question, send it, return the reply text."""
        if self.page is None or self._input is None:
            raise ChatbotError("The browser is not open. Call open() first.")

        before = self._snapshot()
        self._type_question(question)
        self._submit(question)
        return self._wait_for_reply(before, question)

    def screenshot(self, path: str) -> Optional[str]:
        """Save a screenshot for debugging. Returns the path, or None."""
        if self.page is None:
            return None
        try:
            self.page.screenshot(path=path, full_page=False)
            return path
        except Exception:
            return None

    # ------------------------------------------------------------------ steps

    def _find_input(self):
        candidates = []
        if self.selectors.input_selector:
            candidates.append(self.selectors.input_selector)
        candidates.extend(INPUT_CANDIDATES)

        tried = []
        for selector in candidates:
            tried.append(selector)
            try:
                locator = self.page.locator(selector)
                count = min(locator.count(), 5)
            except Exception:
                continue
            for index in range(count):
                element = locator.nth(index)
                try:
                    if element.is_visible() and element.is_enabled():
                        return element, selector
                except Exception:
                    continue

        raise InputNotFound(
            "Could not find a chat box on this page. "
            "Open the page, right-click the message box, choose Inspect, and paste "
            "its CSS selector into 'Chat input selector' (or CHAT_INPUT_SELECTOR "
            "in .env). Selectors tried: " + ", ".join(tried)
        )

    def _dismiss_overlays(self) -> None:
        """Click away cookie/consent banners. Best effort, never fatal."""
        for text in DISMISS_TEXTS:
            if self.page is None:
                return
            try:
                button = self.page.get_by_role("button", name=text, exact=False).first
                if button.count() and button.is_visible():
                    button.click(timeout=2000)
                    self.page.wait_for_timeout(300)
                    self._log(f"Dismissed a banner with '{text}'")
                    return
            except Exception:
                continue

    def _snapshot(self) -> str:
        """Text of the conversation area, used to detect the new reply."""
        selectors = []
        if self.selectors.message_selector:
            selectors.append(self.selectors.message_selector)
        selectors.extend(MESSAGE_CANDIDATES)

        for selector in selectors:
            try:
                locator = self.page.locator(selector).first
                if locator.count() == 0:
                    continue
                if not locator.is_visible():
                    continue
                text = locator.inner_text(timeout=3000)
                if text and text.strip():
                    return text
            except Exception:
                continue
        try:
            return self.page.inner_text("body", timeout=5000)
        except Exception:
            return ""

    def _input_text(self) -> str:
        try:
            return self._input.input_value(timeout=2000) or ""
        except Exception:
            pass
        try:
            return self._input.inner_text(timeout=2000) or ""
        except Exception:
            return ""

    def _type_question(self, question: str) -> None:
        try:
            self._input.click(timeout=5000)
        except Exception:
            pass
        try:
            self._input.fill(question, timeout=10000)
        except Exception:
            # Some contenteditable boxes refuse fill(); type it instead.
            try:
                self._input.click(timeout=5000)
            except Exception:
                pass
            self.page.keyboard.type(question, delay=5)
        self.page.wait_for_timeout(250)

        if not self._input_text().strip():
            raise ChatbotError(
                "The chat box stayed empty after typing. The site may need a "
                "real click into the box first, or the selector may point at the "
                "wrong element. Try setting CHAT_INPUT_SELECTOR to the textarea "
                "or contenteditable div itself."
            )

    def _submit(self, question: str) -> None:
        if self.selectors.send_selector:
            try:
                self.page.locator(self.selectors.send_selector).first.click(timeout=5000)
                self.page.wait_for_timeout(500)
                return
            except Exception as exc:
                raise ChatbotError(
                    f"Could not click the send button ({self.selectors.send_selector}): {exc}"
                ) from exc

        self.page.keyboard.press("Enter")
        self.page.wait_for_timeout(800)

        if self._input_text().strip() == question.strip():
            if not self._click_send_candidate():
                self.page.keyboard.press("Enter")
                self.page.wait_for_timeout(500)

    def _click_send_candidate(self) -> bool:
        """Enter did nothing, so look for a send button. True if one worked."""
        for selector in SEND_CANDIDATES:
            try:
                button = self.page.locator(selector).first
                if button.count() == 0 or not button.is_visible():
                    continue
                button.click(timeout=3000)
                self.page.wait_for_timeout(600)
                if self._input_text().strip() == "":
                    self._log(f"Sent with the button matching: {selector}")
                    return True
            except Exception:
                continue
        return False

    def _wait_for_reply(self, before: str, question: str) -> str:
        deadline = time.monotonic() + self.reply_timeout
        last = before
        changed_at: Optional[float] = None

        while time.monotonic() < deadline:
            self.page.wait_for_timeout(400)
            now = self._snapshot()
            if now != last:
                last = now
                changed_at = time.monotonic()
                continue
            if (
                changed_at is not None
                and now != before
                and now.strip()
                and (time.monotonic() - changed_at) >= self.settle_seconds
            ):
                return self._extract_new(before, now, question)

        if last != before and last.strip():
            # Slow page: nothing settled, but there is new text. Keep it.
            return self._extract_new(before, last, question)

        raise ReplyTimeout(
            f"No reply appeared within {int(self.reply_timeout)} seconds. "
            "The site may need a login, may be rate-limiting, or the reply may "
            "live somewhere this app is not reading. Try CHAT_MESSAGE_SELECTOR, "
            "or raise REPLY_TIMEOUT_SECONDS in .env."
        )

    @staticmethod
    def _extract_new(before: str, after: str, question: str) -> str:
        text = after
        if before and text.startswith(before):
            text = text[len(before):]
        text = text.strip()

        # Drop the echo of the question, which most chat UIs render too.
        asked = question.strip()
        if asked and text.startswith(asked):
            text = text[len(asked):].strip()

        # Collapse runs of blank lines so reports stay readable.
        lines = [line.rstrip() for line in text.splitlines()]
        kept: list[str] = []
        blanks = 0
        for line in lines:
            if line:
                blanks = 0
                kept.append(line)
            else:
                blanks += 1
                if blanks <= 1:
                    kept.append("")
        return "\n".join(kept).strip()
