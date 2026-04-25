"""Routes browser calls to the AIDA browser extension bridge."""
from __future__ import annotations

import time

from aida.controller.browser_server import get_server


def browser_open(url: str) -> str:
    if not url.startswith("http"):
        url = "https://" + url
    get_server().execute("navigate", {"url": url})
    return f"Opened {url}"


def browser_click(text: str | None = None, selector: str | None = None) -> str:
    if text or selector:
        raise NotImplementedError(
            "Extension browser_click currently expects VisionBrowserAgent coordinates, not text or selector."
        )
    return "Click handled by VisionBrowserAgent"


def browser_type(selector: str, value: str) -> str:
    raise NotImplementedError(
        "Extension browser_type currently expects VisionBrowserAgent coordinates, not selectors."
    )


def browser_press(key: str) -> str:
    get_server().execute("key", {"key": key})
    return f"Pressed {key}"


def browser_get_text() -> str:
    return get_server().execute("get_text").get("text", "")[:5000]


def browser_url() -> str:
    return get_server().execute("get_url").get("url", "")


def browser_scroll(amount: int = 500) -> str:
    get_server().execute("scroll", {"delta": amount})
    return f"Scrolled {amount}px"


def browser_wait(selector: str, timeout: int = 10) -> bool:
    deadline = time.time() + timeout
    script = f"Boolean(document.querySelector({selector!r}))"
    while time.time() < deadline:
        try:
            if browser_execute_script(script):
                return True
        except Exception:
            return False
        time.sleep(0.25)
    return False


def browser_execute_script(script: str):
    return get_server().execute("execute_script", {"script": script}).get("result")


def browser_get_html(selector: str | None = None) -> str:
    script = (
        "document.body.innerHTML"
        if selector is None
        else f"(function(){{ const el = document.querySelector({selector!r}); return el ? el.innerHTML : ''; }})()"
    )
    result = browser_execute_script(script)
    return str(result or "")[:10000]


def browser_close() -> str:
    return "Browser stays open (using existing browser)"


def browser_is_connected() -> bool:
    return get_server().is_connected()


def gmail_get_emails(sender: str, count: int = 10) -> list[dict]:
    browser_open(f"https://mail.google.com/mail/u/0/#search/from:{sender}")
    time.sleep(3)
    rows = browser_execute_script(
        f"""
const rows = document.querySelectorAll('.zA');
return Array.from(rows).slice(0, {count}).map((row) => ({{
  subject: row.querySelector('.bog, .y6')?.innerText || '',
  snippet: row.querySelector('.y2')?.innerText || ''
}}));
""".strip()
    )
    return list(rows or [])


def create_email_summary_doc(sender: str, emails: list, summary: str) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_email_summary(sender, emails, summary)


def create_report_doc(title: str, content: str, filename: str | None = None) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_general_report(title, content, filename)

__all__ = [
    "browser_open",
    "browser_click",
    "browser_type",
    "browser_press",
    "browser_get_text",
    "browser_url",
    "browser_scroll",
    "browser_wait",
    "browser_execute_script",
    "browser_get_html",
    "browser_close",
    "browser_is_connected",
    "gmail_get_emails",
    "create_email_summary_doc",
    "create_report_doc",
    "get_server",
]
