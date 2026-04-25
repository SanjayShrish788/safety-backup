"""WebSocket bridge for the AIDA browser extension."""
from __future__ import annotations

import asyncio
import json
import logging
import threading
import time
import uuid
from typing import Callable

import websockets


_WS_SERVER_LOGGER = logging.getLogger("aida.websocket.server")
_WS_SERVER_LOGGER.addHandler(logging.NullHandler())
_WS_SERVER_LOGGER.propagate = False
_WS_SERVER_LOGGER.setLevel(logging.CRITICAL)
logging.getLogger("websockets").setLevel(logging.ERROR)


class BrowserServer:
    def __init__(self, host: str = "localhost", port: int = 8765):
        self.host = host
        self.port = port
        self._websocket = None
        self._loop = None
        self._thread = None
        self._connected = False
        self._started = False
        self._responses: dict[str, dict] = {}
        self._lock = threading.Lock()
        self._screenshot_callback: Callable[[str], None] | None = None

    def start(self):
        if self._thread and self._thread.is_alive():
            return
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def _run(self):
        self._loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self._loop)
        self._loop.run_until_complete(self._serve())

    async def _serve(self):
        async with websockets.serve(
            self._handle,
            self.host,
            self.port,
            max_size=50 * 1024 * 1024,
            # Suppress noisy logs from non-WebSocket probes on this port.
            logger=_WS_SERVER_LOGGER,
            process_request=None,
        ):
            self._started = True
            print(f"Extension server ready on ws://{self.host}:{self.port}")
            await asyncio.Future()

    async def _handle(self, websocket):
        logging.getLogger("websockets").setLevel(logging.ERROR)

        if self._websocket is not None and self._websocket != websocket:
            old = self._websocket
            self._websocket = None
            try:
                await old.close()
            except Exception:
                pass

        was_connected = self._connected
        self._websocket = websocket
        self._connected = True
        if not was_connected:
            print("✓ Browser extension connected!")
        try:
            async for message in websocket:
                try:
                    data = json.loads(message)
                    if "id" in data and "result" in data:
                        result = data["result"]
                        screenshot_b64 = result.get("screenshot") if isinstance(result, dict) else None
                        if screenshot_b64 and self._screenshot_callback:
                            try:
                                self._screenshot_callback(screenshot_b64)
                            except Exception as exc:
                                print(f"Screenshot callback error: {exc}")
                        with self._lock:
                            self._responses[data["id"]] = result
                except json.JSONDecodeError:
                    pass
        except websockets.exceptions.ConnectionClosed:
            pass
        except Exception as exc:
            err = str(exc).lower()
            if "handshake" not in err and "eof" not in err:
                print(f"Extension error: {exc}")
        finally:
            if self._websocket == websocket:
                self._connected = False
                self._websocket = None

    def set_screenshot_callback(self, callback: Callable[[str], None] | None):
        self._screenshot_callback = callback

    def is_connected(self) -> bool:
        return self._connected

    def execute(self, action: str, params: dict = None, timeout: int = 15) -> dict:
        if not self._connected:
            raise Exception("Browser extension not connected")

        cmd_id = str(uuid.uuid4())
        command = {
            "id": cmd_id,
            "action": action,
            "params": params or {},
        }

        asyncio.run_coroutine_threadsafe(
            self._send(json.dumps(command)),
            self._loop,
        )

        start = time.time()
        while time.time() - start < timeout:
            with self._lock:
                if cmd_id in self._responses:
                    return self._responses.pop(cmd_id)
            time.sleep(0.05)

        raise Exception(f"Timeout waiting for browser response ({timeout}s)")

    async def _send(self, message: str):
        if self._websocket:
            await self._websocket.send(message)


_server: BrowserServer | None = None
_server_lock = threading.Lock()


def get_server() -> BrowserServer:
    global _server
    with _server_lock:
        if _server is None:
            _server = BrowserServer()
            _server.start()
            # Wait up to 5 seconds for the websocket server to bind.
            for _ in range(10):
                if _server._started:
                    break
                time.sleep(0.5)
            if not _server._started:
                _server = None
                raise RuntimeError("Browser server failed to start within 5 seconds")
    return _server
