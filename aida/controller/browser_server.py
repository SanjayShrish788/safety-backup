"""WebSocket bridge between AIDA and the browser extension."""
from __future__ import annotations

import asyncio
import json
import threading
import time
import uuid
from typing import Any

import websockets
from websockets.asyncio.server import ServerConnection


class BrowserServer:
    """Runs a local WebSocket server for the AIDA browser extension."""

    def __init__(self, host: str = "localhost", port: int = 8765):
        self.host = host
        self.port = port
        self._websocket: ServerConnection | None = None
        self._pending: dict[str, asyncio.Future[Any]] = {}
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._connected = False
        self._ready = threading.Event()

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run_server, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=3)
        print(f"Browser server started on ws://{self.host}:{self.port}")

    def _run_server(self) -> None:
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.create_task(self._serve())
        self._ready.set()
        self._loop.run_forever()

    async def _serve(self) -> None:
        async with websockets.serve(self._handle_connection, self.host, self.port):
            await asyncio.Future()

    async def _handle_connection(self, websocket: ServerConnection) -> None:
        self._websocket = websocket
        self._connected = True
        print("Browser extension connected!")
        try:
            async for message in websocket:
                data = json.loads(message)
                command_id = data.get("id")
                if command_id and "result" in data:
                    future = self._pending.pop(command_id, None)
                    if future is not None and not future.done():
                        future.set_result(data["result"])
        except websockets.exceptions.ConnectionClosed:
            pass
        finally:
            self._connected = False
            self._websocket = None
            for command_id, future in list(self._pending.items()):
                if not future.done():
                    future.set_exception(
                        RuntimeError("Browser extension disconnected while waiting for a response.")
                    )
                self._pending.pop(command_id, None)
            print("Browser extension disconnected")

    def is_connected(self) -> bool:
        return self._connected and self._websocket is not None

    def execute(self, action: str, params: dict[str, Any] | None = None, timeout: int = 10) -> dict[str, Any]:
        if self._loop is None:
            raise RuntimeError("Browser server is not running.")
        if not self.is_connected():
            raise RuntimeError(
                "Browser extension not connected. Please install AIDA Bridge in Edge or Chrome and wait for the badge to show ON."
            )

        command_id = str(uuid.uuid4())
        future = asyncio.run_coroutine_threadsafe(
            self._execute_async(command_id, action, params or {}, timeout),
            self._loop,
        )
        return future.result(timeout=timeout + 2)

    async def _execute_async(
        self,
        command_id: str,
        action: str,
        params: dict[str, Any],
        timeout: int,
    ) -> dict[str, Any]:
        if self._websocket is None:
            raise RuntimeError("Browser extension socket is not available.")

        response_future: asyncio.Future[Any] = self._loop.create_future()
        self._pending[command_id] = response_future
        command = {"id": command_id, "action": action, "params": params}

        try:
            await self._websocket.send(json.dumps(command))
            result = await asyncio.wait_for(response_future, timeout=timeout)
            return result
        finally:
            self._pending.pop(command_id, None)


_server: BrowserServer | None = None


def get_server() -> BrowserServer:
    global _server
    if _server is None:
        _server = BrowserServer()
        _server.start()
        time.sleep(0.2)
    return _server


def browser_open(url: str) -> str:
    if not url.startswith("http"):
        url = "https://" + url
    get_server().execute("navigate", {"url": url})
    return f"Opened {url}"


def browser_click(text: str | None = None, selector: str | None = None) -> str:
    result = get_server().execute("click", {"text": text, "selector": selector})
    if result.get("error"):
        return f"Click failed: {result['error']}"
    return "Clicked successfully"


def browser_type(selector: str, value: str) -> str:
    result = get_server().execute("type", {"selector": selector, "value": value})
    if result.get("error"):
        return f"Type failed: {result['error']}"
    return f"Typed: {value}"


def browser_press(key: str) -> str:
    result = get_server().execute("press_key", {"key": key})
    if result.get("error"):
        return f"Key press failed: {result['error']}"
    return f"Pressed {key}"


def browser_get_text() -> str:
    result = get_server().execute("get_text")
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("text", "")[:5000]


def browser_url() -> str:
    result = get_server().execute("get_url")
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("url", "")


def browser_scroll(amount: int = 500) -> str:
    result = get_server().execute("scroll", {"amount": amount})
    if result.get("error"):
        return f"Scroll failed: {result['error']}"
    return f"Scrolled {amount}px"


def browser_wait(selector: str, timeout: int = 10) -> bool:
    result = get_server().execute(
        "wait_for_element",
        {"selector": selector},
        timeout=timeout + 1,
    )
    if result.get("error"):
        return False
    return bool(result.get("found", False))


def browser_execute_script(script: str) -> Any:
    result = get_server().execute("execute_script", {"script": script})
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("result")


def browser_get_html(selector: str | None = None) -> str:
    result = get_server().execute("get_html", {"selector": selector})
    if result.get("error"):
        raise RuntimeError(result["error"])
    return result.get("html", "")[:10000]


def browser_close() -> str:
    return "Browser stays open (using existing browser)"


def browser_is_connected() -> bool:
    return get_server().is_connected()


def gmail_get_emails(sender: str, count: int = 10) -> list[dict[str, Any]]:
    browser_open(f"https://mail.google.com/mail/u/0/#search/from:{sender}")
    time.sleep(3)

    rows_data = browser_execute_script(
        f"""
const rows = document.querySelectorAll('.zA');
return Array.from(rows).slice(0, {count}).map((row) => ({{
  subject: row.querySelector('.bog, .y6')?.innerText || '',
  snippet: row.querySelector('.y2')?.innerText || ''
}}));
""".strip()
    )

    if not rows_data:
        return []

    emails: list[dict[str, Any]] = []
    for index, row in enumerate(rows_data[:count]):
        try:
            browser_execute_script(
                f"""
const rows = document.querySelectorAll('.zA');
if (rows[{index}]) {{
  rows[{index}].click();
  true;
}} else {{
  false;
}}
""".strip()
            )
            time.sleep(1.5)
            body = browser_execute_script(
                "const body = document.querySelector('.a3s'); return body ? body.innerText : '';"
            )
            emails.append(
                {
                    "index": index + 1,
                    "subject": row.get("subject", ""),
                    "snippet": row.get("snippet", ""),
                    "body": (body or "")[:2000],
                }
            )
            browser_execute_script("window.history.back();")
            time.sleep(1.5)
        except Exception:
            emails.append(
                {
                    "index": index + 1,
                    "subject": row.get("subject", f"Email {index + 1}"),
                    "snippet": row.get("snippet", ""),
                    "body": "",
                }
            )
    return emails


def create_email_summary_doc(sender: str, emails: list, summary: str) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_email_summary(sender, emails, summary)


def create_report_doc(title: str, content: str, filename: str | None = None) -> str:
    from aida.controller.docx_generator import DocxGenerator

    gen = DocxGenerator()
    return gen.create_general_report(title, content, filename)
