"""Playwright browser automation controller for AIDA."""
from __future__ import annotations

import base64
import time
from pathlib import Path

from playwright.sync_api import BrowserContext, Page, sync_playwright


class BrowserController:
    def __init__(self, browser_type: str = "chromium"):
        """
        browser_type: 'chromium', 'chrome', or 'edge'
        """
        self._playwright = None
        self._browser: BrowserContext | None = None
        self._page: Page | None = None
        self.browser_type = browser_type
        self.session_dir = Path("aida/browser_sessions")
        self.session_dir.mkdir(parents=True, exist_ok=True)

    def launch(self, headless: bool = False) -> bool:
        """Launch browser. headless=False means user sees it."""
        self._playwright = sync_playwright().start()

        session_path = self.session_dir / self.browser_type
        session_path.mkdir(parents=True, exist_ok=True)

        try:
            if self.browser_type == "chromium":
                self._browser = self._playwright.chromium.launch_persistent_context(
                    user_data_dir=str(session_path),
                    headless=headless,
                    args=["--start-maximized"],
                )
            elif self.browser_type == "chrome":
                self._browser = self._playwright.chromium.launch_persistent_context(
                    user_data_dir=str(session_path),
                    headless=headless,
                    channel="chrome",
                    args=["--start-maximized"],
                )
            elif self.browser_type == "edge":
                self._browser = self._playwright.chromium.launch_persistent_context(
                    user_data_dir=str(session_path),
                    headless=headless,
                    channel="msedge",
                    args=["--start-maximized"],
                )
            else:
                raise ValueError("browser_type must be 'chromium', 'chrome', or 'edge'")
        except Exception as exc:
            print(f"Channel launch failed: {exc}")
            print("Falling back to Chromium...")
            self.browser_type = "chromium"
            fallback_path = self.session_dir / "chromium"
            fallback_path.mkdir(parents=True, exist_ok=True)
            self._browser = self._playwright.chromium.launch_persistent_context(
                user_data_dir=str(fallback_path),
                headless=headless,
                args=["--start-maximized"],
            )

        if self._browser.pages:
            self._page = self._browser.pages[0]
        else:
            self._page = self._browser.new_page()

        return True

    def navigate(self, url: str) -> str:
        """Navigate to a URL."""
        page = self._ensure_page()
        if not url.startswith("http"):
            url = "https://" + url
        page.goto(url, wait_until="domcontentloaded")
        time.sleep(1)
        return f"Navigated to {url}"

    def find_and_click(self, selector: str | None = None, text: str | None = None) -> str:
        """Click an element by CSS selector or visible text."""
        page = self._ensure_page()
        try:
            if text:
                page.get_by_text(text, exact=False).first.click(timeout=5000)
            elif selector:
                page.locator(selector).first.click(timeout=5000)
            else:
                return "Click failed: selector or text is required"
            time.sleep(0.5)
            return "Clicked successfully"
        except Exception as exc:
            return f"Click failed: {str(exc)[:100]}"

    def find_and_type(
        self,
        selector: str | None = None,
        text: str | None = None,
        value: str = "",
    ) -> str:
        """Type into an input field."""
        page = self._ensure_page()
        try:
            if text:
                el = page.get_by_text(text, exact=False).first
            elif selector:
                el = page.locator(selector).first
            else:
                return "Type failed: selector or text is required"
            el.fill(value, timeout=5000)
            time.sleep(0.3)
            return "Typed successfully"
        except Exception as exc:
            return f"Type failed: {str(exc)[:100]}"

    def press_key(self, key: str) -> str:
        """Press a keyboard key. e.g. 'Enter', 'Tab'."""
        page = self._ensure_page()
        page.keyboard.press(key)
        time.sleep(0.3)
        return f"Pressed {key}"

    def get_page_text(self) -> str:
        """Get all visible text from current page."""
        return self._ensure_page().inner_text("body")

    def get_elements_text(self, selector: str) -> list[str]:
        """Get text from all matching elements."""
        elements = self._ensure_page().locator(selector).all()
        return [el.inner_text() for el in elements]

    def wait_for_element(self, selector: str, timeout: int = 10000) -> bool:
        """Wait for an element to appear."""
        try:
            self._ensure_page().wait_for_selector(selector, timeout=timeout)
            return True
        except Exception:
            return False

    def screenshot(self) -> str:
        """Take screenshot of browser, return base64."""
        img_bytes = self._ensure_page().screenshot()
        return base64.b64encode(img_bytes).decode()

    def get_current_url(self) -> str:
        """Get current page URL."""
        return self._ensure_page().url

    def get_page_title(self) -> str:
        """Get current page title."""
        return self._ensure_page().title()

    def scroll_down(self, amount: int = 500) -> str:
        """Scroll down by amount pixels."""
        self._ensure_page().mouse.wheel(0, amount)
        time.sleep(0.5)
        return f"Scrolled down {amount}px"

    def search_in_page(self, query: str) -> str:
        """Use Ctrl+F to search in page."""
        page = self._ensure_page()
        page.keyboard.press("Control+f")
        time.sleep(0.3)
        page.keyboard.type(query)
        time.sleep(0.5)
        return f"Searching for: {query}"

    def close(self):
        """Close browser cleanly."""
        if self._browser:
            self._browser.close()
        if self._playwright:
            self._playwright.stop()
        self._browser = None
        self._page = None
        self._playwright = None

    def is_open(self) -> bool:
        """Check if browser is currently open."""
        return self._browser is not None

    def gmail_search_by_sender(self, sender_email: str) -> list[dict]:
        """
        Search Gmail for emails from a specific sender.
        Returns list of email subjects and snippets.
        """
        page = self._ensure_page()
        search_url = f"https://mail.google.com/mail/u/0/#search/from:{sender_email}"
        page.goto(search_url, wait_until="domcontentloaded")
        time.sleep(3)

        page.wait_for_selector('[data-testid="email-item"], .zA', timeout=10000)

        emails = []
        rows = page.locator(".zA").all()[:10]

        for row in rows:
            try:
                subject = row.locator(".bog, .y6").first.inner_text()
                snippet = row.locator(".y2").first.inner_text()
                emails.append({"subject": subject, "snippet": snippet})
            except Exception:
                continue

        return emails

    def gmail_open_email(self, index: int = 0) -> str:
        """Open an email by index in the list."""
        page = self._ensure_page()
        rows = page.locator(".zA").all()
        if index < len(rows):
            rows[index].click()
            time.sleep(2)
            return page.locator(".a3s, .gmail_default").first.inner_text()
        return "Email not found"

    def gmail_is_logged_in(self) -> bool:
        """Check if user is logged in to Gmail."""
        self.navigate("https://mail.google.com")
        time.sleep(3)
        current_url = self._ensure_page().url
        return "accounts.google.com" not in current_url

    def gmail_login(self, email: str, password: str) -> bool:
        """
        Login to Gmail with provided credentials.
        Returns True if successful.
        """
        page = self._ensure_page()
        self.navigate("https://accounts.google.com")
        time.sleep(2)

        page.fill('[type="email"]', email)
        page.press('[type="email"]', "Enter")
        time.sleep(2)

        page.fill('[type="password"]', password)
        page.press('[type="password"]', "Enter")
        time.sleep(3)

        return "myaccount.google.com" in page.url or "mail.google.com" in page.url

    def gmail_get_recent_emails(self, sender: str, count: int = 10) -> list[dict]:
        """
        Get recent emails from a sender with full content.
        Returns list of dicts with subject + body.
        """
        page = self._ensure_page()
        self.gmail_search_by_sender(sender)
        time.sleep(2)

        emails = []
        rows = page.locator(".zA").all()[:count]

        for i, row in enumerate(rows):
            try:
                subject = row.locator(".bog, .y6").first.inner_text()
                row.click()
                time.sleep(1.5)

                try:
                    body = page.locator(".a3s").first.inner_text()
                except Exception:
                    body = "Could not extract body"

                emails.append({"index": i + 1, "subject": subject, "body": body[:2000]})

                page.go_back()
                time.sleep(1.5)

            except Exception as exc:
                emails.append(
                    {
                        "index": i + 1,
                        "subject": f"Error: {str(exc)[:50]}",
                        "body": "",
                    }
                )

        return emails

    def _ensure_page(self) -> Page:
        if self._page is None:
            raise RuntimeError("Browser is not open. Call launch() first.")
        return self._page
