"""Edge-only browser automation helpers exposed to AIDA-generated code."""
from __future__ import annotations

import base64
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

_playwright_instance = None
_browser_context = None
_page = None
_last_url = None


def _page_is_alive(page) -> bool:
    try:
        return page is not None and not page.is_closed()
    except Exception:
        return False


def _reset_browser_state() -> None:
    global _playwright_instance, _browser_context, _page
    try:
        if _browser_context:
            _browser_context.close()
    except Exception:
        pass
    try:
        if _playwright_instance:
            _playwright_instance.stop()
    except Exception:
        pass
    _playwright_instance = None
    _browser_context = None
    _page = None


def _get_page():
    global _playwright_instance, _browser_context, _page

    if _page_is_alive(_page):
        return _page

    _page = None
    if _browser_context is not None:
        try:
            for page in _browser_context.pages:
                if _page_is_alive(page):
                    _page = page
                    return _page
        except Exception:
            _browser_context = None

    _playwright_instance = sync_playwright().start()

    session_path = Path("aida/browser_sessions/edge")
    session_path.mkdir(parents=True, exist_ok=True)

    try:
        _browser_context = _playwright_instance.chromium.launch_persistent_context(
            user_data_dir=str(session_path),
            channel="msedge",
            headless=False,
            args=["--start-maximized"],
        )
    except Exception as exc:
        print(f"Edge failed: {exc}, using Chromium")
        _browser_context = _playwright_instance.chromium.launch_persistent_context(
            user_data_dir=str(session_path),
            headless=False,
            args=["--start-maximized"],
        )

    for page in _browser_context.pages:
        if _page_is_alive(page):
            _page = page
            break
    else:
        _page = _browser_context.new_page()

    return _page


def browser_open(url: str) -> str:
    global _last_url
    page = _get_page()
    if not url.startswith("http"):
        url = "https://" + url
    _last_url = url
    page.goto(url, wait_until="domcontentloaded")
    time.sleep(1.5)
    return f"Opened {url}"


def browser_click(text: str | None = None, selector: str | None = None) -> str:
    page = _get_page()
    try:
        if text:
            page.get_by_text(text, exact=False).first.click(timeout=5000)
        elif selector:
            page.locator(selector).first.click(timeout=5000)
        time.sleep(0.5)
        return "Clicked successfully"
    except Exception as exc:
        return f"Click failed: {str(exc)[:100]}"


def browser_type(selector: str, value: str) -> str:
    page = _get_page()
    try:
        page.locator(selector).first.fill(value, timeout=5000)
        time.sleep(0.3)
        return f"Typed: {value}"
    except Exception as exc:
        return f"Type failed: {str(exc)[:100]}"


def browser_press(key: str) -> str:
    page = _get_page()
    page.keyboard.press(key)
    time.sleep(0.3)
    return f"Pressed {key}"


def browser_get_text() -> str:
    page = _get_page()
    try:
        return page.inner_text("body")[:5000]
    except Exception:
        _reset_browser_state()
        page = _get_page()
        if _last_url:
            page.goto(_last_url, wait_until="domcontentloaded")
            time.sleep(1.5)
        return page.inner_text("body")[:5000]


def browser_url() -> str:
    page = _get_page()
    return page.url


def browser_scroll(amount: int = 500) -> str:
    page = _get_page()
    page.mouse.wheel(0, amount)
    time.sleep(0.5)
    return f"Scrolled {amount}px"


def browser_wait(selector: str, timeout: int = 10) -> bool:
    page = _get_page()
    try:
        page.wait_for_selector(selector, timeout=timeout * 1000)
        return True
    except Exception:
        return False


def browser_screenshot() -> str:
    page = _get_page()
    return base64.b64encode(page.screenshot()).decode()


def browser_close() -> str:
    global _playwright_instance, _browser_context, _page
    try:
        if _browser_context:
            _browser_context.close()
        if _playwright_instance:
            _playwright_instance.stop()
    except Exception:
        pass
    _playwright_instance = None
    _browser_context = None
    _page = None
    return "Browser closed"


def gmail_get_emails(sender: str, count: int = 10) -> list:
    page = _get_page()

    search_url = f"https://mail.google.com/mail/u/0/#search/from:{sender}"
    page.goto(search_url, wait_until="domcontentloaded")
    time.sleep(3)

    emails = []
    rows = page.locator(".zA").all()[:count]

    for i, row in enumerate(rows):
        try:
            subject = row.locator(".bog, .y6").first.inner_text()
            row.click()
            time.sleep(1.5)

            try:
                body = page.locator(".a3s").first.inner_text()[:2000]
            except Exception:
                body = "Could not extract body"

            emails.append({"index": i + 1, "subject": subject, "body": body})

            page.go_back()
            time.sleep(1.5)

        except Exception:
            continue

    return emails


def create_email_summary_doc(sender: str, emails: list, summary: str) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_email_summary(sender, emails, summary)


def create_report_doc(title: str, content: str, filename: str | None = None) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_general_report(title, content, filename)
