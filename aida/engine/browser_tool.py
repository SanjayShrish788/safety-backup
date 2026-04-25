"""Browser and document tool functions exposed to AIDA-generated code."""
from __future__ import annotations

import base64
import subprocess
import sys
import time
import traceback
from pathlib import Path

import psutil


_browser = None

BROWSER_PATHS = {
    "edge": [
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ],
    "chrome": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ],
}


def get_browser_executable(browser_name: str) -> str | None:
    """Find the executable path for a browser."""
    paths = BROWSER_PATHS.get(browser_name, [])
    for path in paths:
        if Path(path).exists():
            return path
    return None


def get_browser(browser_type: str | None = None):
    global _browser
    try:
        from aida.controller.browser_controller import BrowserController
        import os

        if _browser is None or not _browser.is_open():
            btype = browser_type or os.getenv("AIDA_BROWSER", "chromium")
            _browser = BrowserController(btype)
            _browser.launch(headless=False)
        return _browser
    except Exception as exc:
        print(f"Browser launch error: {exc}", file=sys.stderr)
        traceback.print_exc()
        raise


def detect_open_browsers() -> dict:
    """
    Detect which browsers are currently running.
    Returns dict: {'edge': True/False, 'chrome': True/False, 'firefox': True/False}
    """
    open_browsers = {
        "edge": False,
        "chrome": False,
        "firefox": False,
    }

    browser_processes = {
        "edge": ["msedge.exe", "msedge"],
        "chrome": ["chrome.exe", "chrome"],
        "firefox": ["firefox.exe", "firefox"],
    }

    for proc in psutil.process_iter(["name"]):
        try:
            proc_name = (proc.info["name"] or "").lower()
            for browser, process_names in browser_processes.items():
                if any(process_name in proc_name for process_name in process_names):
                    open_browsers[browser] = True
        except Exception:
            continue

    return open_browsers


def get_open_browser_names() -> list:
    """Get list of currently open browser names."""
    detected = detect_open_browsers()
    return [browser for browser, is_open in detected.items() if is_open]


def connect_to_existing_browser(browser_name: str) -> str:
    """
    Connect Playwright to an already-open browser using CDP.
    Works for Edge and Chrome when launched with a remote debugging port.
    """
    global _browser

    try:
        from playwright.sync_api import sync_playwright

        cdp_ports = {
            "edge": 9222,
            "chrome": 9223,
        }

        port = cdp_ports.get(browser_name, 9222)

        pw = sync_playwright().start()
        browser_raw = pw.chromium.connect_over_cdp(f"http://localhost:{port}")

        context = browser_raw.contexts[0]
        page = context.pages[0] if context.pages else context.new_page()

        class ExistingBrowserWrapper:
            def __init__(self, browser, pg, playwright):
                self._browser = browser
                self._page = pg
                self._playwright = playwright

            def navigate(self, url):
                if not url.startswith("http"):
                    url = "https://" + url
                self._page.goto(url, wait_until="domcontentloaded")
                import time

                time.sleep(1)
                return f"Navigated to {url}"

            def is_open(self):
                return True

            def get_current_url(self):
                return self._page.url

            def get_page_text(self):
                return self._page.inner_text("body")

            def find_and_click(self, selector=None, text=None):
                if text:
                    self._page.get_by_text(text, exact=False).first.click()
                elif selector:
                    self._page.locator(selector).first.click()
                return "Clicked"

            def find_and_type(self, selector=None, text=None, value=""):
                if selector:
                    self._page.locator(selector).first.fill(value)
                elif text:
                    self._page.get_by_text(text, exact=False).first.fill(value)
                return "Typed"

            def press_key(self, key):
                self._page.keyboard.press(key)
                return f"Pressed {key}"

            def screenshot(self):
                return base64.b64encode(self._page.screenshot()).decode()

            def wait_for_element(self, selector, timeout=10000):
                try:
                    self._page.wait_for_selector(selector, timeout=timeout)
                    return True
                except Exception:
                    return False

            def scroll_down(self, amount=500):
                self._page.mouse.wheel(0, amount)
                return f"Scrolled {amount}px"

            def close(self):
                pass

            def gmail_get_recent_emails(self, sender, count=10):
                from aida.controller.browser_controller import BrowserController

                temp = BrowserController.__new__(BrowserController)
                temp._page = self._page
                return temp.gmail_get_recent_emails(sender, count)

        _browser = ExistingBrowserWrapper(browser_raw, page, pw)
        return f"Connected to existing {browser_name}"

    except Exception as exc:
        return f"Could not connect to {browser_name}: {exc}"


def smart_browser_init() -> str:
    """
    Smart browser initialization:
    1. Detect open browsers
    2. Return status message for agent to report to user
    3. Agent asks user which to use
    4. Call use_browser(browser_name) based on response
    """
    open_browsers = get_open_browser_names()

    if not open_browsers:
        return "NO_BROWSER_OPEN"
    if len(open_browsers) == 1:
        return f"SINGLE_BROWSER:{open_browsers[0]}"
    return f"MULTIPLE_BROWSERS:{','.join(open_browsers)}"


def use_browser(browser_name: str, url: str | None = None) -> str:
    """
    Use a specific browser.
    For Edge/Chrome: launch with Playwright channel.
    For Chromium: use built-in Playwright browser.
    """
    global _browser
    browser_name = browser_name.lower().strip()
    browser_aliases = {
        "microsoft edge": "edge",
        "msedge": "edge",
        "google chrome": "chrome",
        "chromium": "chromium",
    }
    browser_name = browser_aliases.get(browser_name, browser_name)

    try:
        from aida.controller.browser_controller import BrowserController

        if _browser and _browser.is_open():
            try:
                _browser.close()
            except Exception:
                pass
            _browser = None

        if browser_name == "chromium":
            _browser = BrowserController("chromium")
            _browser.launch(headless=False)
        elif browser_name in ["edge", "chrome"]:
            exe = get_browser_executable(browser_name)
            if not exe:
                _browser = BrowserController(browser_name)
                _browser.launch(headless=False)
            else:
                _browser = BrowserController(browser_name)
                _browser.launch(headless=False)
        else:
            _browser = BrowserController("chromium")
            _browser.launch(headless=False)
            browser_name = "chromium"

        if url and _browser:
            if not url.startswith("http"):
                url = "https://" + url
            result = _browser.navigate(url)
            return f"Opened {browser_name} and {result}"

        return f"Opened {browser_name} successfully"

    except Exception as exc:
        exe = get_browser_executable(browser_name)
        if exe:
            cmd = [exe]
            if url:
                cmd.append(url)
            subprocess.Popen(cmd)
            time.sleep(2)

            from aida.controller.browser_controller import BrowserController

            _browser = BrowserController("chromium")
            _browser.launch(headless=False)
            if url:
                _browser.navigate(url)
            return f"Opened {browser_name} via system"

        return f"Error: {str(exc)[:100]}"


def browser_open(url: str) -> str:
    """Open a URL in the browser."""
    b = get_browser()
    return b.navigate(url)


def browser_click(text: str | None = None, selector: str | None = None) -> str:
    """Click an element by visible text or CSS selector."""
    b = get_browser()
    return b.find_and_click(selector=selector, text=text)


def browser_type(
    selector: str | None = None,
    text_label: str | None = None,
    value: str = "",
) -> str:
    """Type into an input field."""
    b = get_browser()
    return b.find_and_type(selector=selector, text=text_label, value=value)


def browser_press(key: str) -> str:
    """Press a keyboard key."""
    b = get_browser()
    return b.press_key(key)


def browser_get_text() -> str:
    """Get all text from current page."""
    b = get_browser()
    return b.get_page_text()[:5000]


def browser_screenshot() -> str:
    """Take screenshot of browser."""
    b = get_browser()
    return b.screenshot()


def browser_wait(selector: str, timeout: int = 10) -> bool:
    """Wait for element to appear."""
    b = get_browser()
    return b.wait_for_element(selector, timeout * 1000)


def browser_scroll(amount: int = 500) -> str:
    """Scroll down the page."""
    b = get_browser()
    return b.scroll_down(amount)


def browser_url() -> str:
    """Get current URL."""
    b = get_browser()
    return b.get_current_url()


def browser_close() -> str:
    """Close the browser."""
    global _browser
    if _browser:
        _browser.close()
        _browser = None
    return "Browser closed"


def gmail_get_emails(sender_email: str, count: int = 10) -> list:
    """
    Get recent emails from a sender in Gmail.
    Opens Gmail if not already open.
    Returns list of dicts with subject and body.
    """
    b = get_browser()

    current_url = b.get_current_url()
    if "mail.google.com" not in current_url:
        b.navigate("https://mail.google.com")
        import time

        time.sleep(3)

    return b.gmail_get_recent_emails(sender_email, count)


def create_email_summary_doc(sender: str, emails: list, summary: str) -> str:
    """
    Create a Word document summarizing emails.
    Returns the file path.
    """
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_email_summary(sender, emails, summary)


def create_report_doc(title: str, content: str, filename: str | None = None) -> str:
    """
    Create a general Word document report.
    Returns the file path.
    """
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_general_report(title, content, filename)
