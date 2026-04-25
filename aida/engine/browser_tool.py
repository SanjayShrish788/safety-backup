"""Browser and document tool functions exposed to AIDA-generated code."""
from __future__ import annotations


_browser = None


def get_browser():
    global _browser
    from aida.controller.browser_controller import BrowserController
    import os

    if _browser is None or not _browser.is_open():
        browser_type = os.getenv("AIDA_BROWSER", "chromium")
        _browser = BrowserController(browser_type)
        _browser.launch(headless=False)
    return _browser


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
