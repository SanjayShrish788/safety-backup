"""AgentController — runs the engine in a QThread and bridges to the GUI via signals."""
import base64
import os
import threading
import pathlib

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap

from dotenv import load_dotenv

load_dotenv()


class _Worker(QThread):
    """Runs one engine chat call and emits typed signals for each chunk."""

    message_chunk    = pyqtSignal(str)
    message_complete = pyqtSignal()
    screenshot_taken = pyqtSignal(QPixmap)
    action_logged    = pyqtSignal(str, str)   # (event_type, message)
    code_executing   = pyqtSignal(str)         # code text
    error_occurred   = pyqtSignal(str)
    rate_limit_hit   = pyqtSignal()
    task_finished    = pyqtSignal()

    def __init__(self, engine, prompt: str):
        super().__init__()
        self._engine = engine
        self._prompt = prompt

    def run(self):
        import sys, pathlib
        _dbg = pathlib.Path("debug_chunks.txt").open("a", buffering=1)
        _dbg.write(f"\n=== NEW RUN: {self._prompt!r} ===\n")
        try:
            self.action_logged.emit("thinking", "Sending prompt to LLM…")
            stream = self._engine.chat(
                message=self._prompt,
                display=False,
                stream=True,
            )
            _dbg.write(f"stream type: {type(stream)}\n")
            count = 0
            for chunk in stream:
                count += 1
                _dbg.write(f"chunk #{count}: {chunk}\n")
                _dbg.flush()
                if self.isInterruptionRequested():
                    break
                self._handle(chunk)
            _dbg.write(f"=== DONE: {count} chunks total ===\n")
        except Exception as exc:
            _dbg.write(f"EXCEPTION: {type(exc).__name__}: {exc}\n")
            self._handle_error(exc)
        finally:
            _dbg.close()
            self.task_finished.emit()

    def _get_clean_error_message(self, exc: Exception) -> str:
        error_str = str(exc).lower()

        if ("ratelimit" in error_str or "rate_limit" in error_str
                or "429" in error_str or "resource_exhausted" in error_str
                or "quota" in error_str):
            return "⚠ Rate limit reached. Switch to Flash Lite in Settings for unlimited quota."

        if ("midstream" in error_str or "fallback" in error_str):
            return "⚠ Rate limit reached. Please wait or switch to Flash Lite in Settings."

        if ("authentication" in error_str or "api_key" in error_str
                or "401" in error_str):
            return "⚠ Invalid API key. Please check Settings."

        if ("connection" in error_str or "network" in error_str
                or "timeout" in error_str):
            return "⚠ Connection error. Check your internet."

        return "⚠ Unexpected error. Check action log for details."

    def _handle_error(self, exc: Exception):
        full = str(exc)
        self.action_logged.emit("error", f"Error detail: {full[:400]}")
        clean = self._get_clean_error_message(exc)
        self.error_occurred.emit(clean)
        error_str = str(exc).lower()
        if ("ratelimit" in error_str or "rate_limit" in error_str
                or "429" in error_str or "resource_exhausted" in error_str
                or "quota" in error_str or "midstream" in error_str
                or "fallback" in error_str):
            self.rate_limit_hit.emit()

    def _handle(self, chunk: dict):
        ctype   = chunk.get("type", "")
        role    = chunk.get("role", "")
        fmt     = chunk.get("format", "")
        content = chunk.get("content", "")
        is_start = chunk.get("start", False)
        is_end   = chunk.get("end",   False)

        # RAW debug — visible in action log
        self.action_logged.emit(
            "thinking",
            f"RAW role={role!r} type={ctype!r} start={is_start} end={is_end} "
            f"content={str(content)[:60]!r}",
        )

        # ── LLM text message ────────────────────────────────────────────────
        if role == "assistant" and ctype == "message":
            if is_end:
                self.message_complete.emit()
            elif not is_start and content:
                self.message_chunk.emit(content)

        # ── LLM code block ──────────────────────────────────────────────────
        elif role == "assistant" and ctype == "code":
            if is_start:
                self.action_logged.emit("action", f"Writing {fmt} code…")
            elif is_end:
                self.code_executing.emit(content)

        # ── Confirmation (engine about to run code) ──────────────────────────
        elif ctype == "confirmation":
            inner = content if isinstance(content, dict) else {}
            lang  = inner.get("format", "code")
            code  = inner.get("content", "")
            self.action_logged.emit("action", f"Executing {lang} code…")
            self.code_executing.emit(code)

        # ── Computer console output ──────────────────────────────────────────
        elif role == "computer" and ctype == "console":
            if fmt == "output" and content and not is_start and not is_end:
                snippet = str(content).strip()[:120]
                self.action_logged.emit("success", f"Output: {snippet}")

        # ── Computer image (screenshot) ──────────────────────────────────────
        elif role == "computer" and ctype == "image":
            pixmap = self._to_pixmap(fmt, content)
            if pixmap and not pixmap.isNull():
                self.action_logged.emit("action", "Screenshot captured")
                self.screenshot_taken.emit(pixmap)

    @staticmethod
    def _to_pixmap(fmt: str, content: str) -> QPixmap | None:
        try:
            if "base64" in fmt:
                data = base64.b64decode(content)
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                return pixmap
            # File path fallback
            p = pathlib.Path(content)
            if p.exists():
                return QPixmap(str(p))
        except Exception:
            pass
        return None


class AgentController(QObject):
    """Public API consumed by MainWindow."""

    message_chunk    = pyqtSignal(str)
    message_complete = pyqtSignal()
    screenshot_taken = pyqtSignal(QPixmap)
    action_logged    = pyqtSignal(str, str)
    code_executing   = pyqtSignal(str)
    error_occurred   = pyqtSignal(str)
    rate_limit_hit   = pyqtSignal()
    task_finished    = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker: _Worker | None = None
        self._engine = self._make_engine()

    def _make_engine(self):
        from aida.engine.core import OpenInterpreter
        engine = OpenInterpreter(
            auto_run=True,
            disable_telemetry=True,
            conversation_history=False,
        )
        engine.llm.model          = os.getenv("AIDA_MODEL", "gemini/gemini-2.5-flash")
        engine.llm.api_key        = os.getenv("GEMINI_API_KEY", "")
        engine.llm.supports_vision = True
        engine.computer.emit_images = True
        # Tell the LLM to save and display screenshots inline so the viewer picks them up
        engine.custom_instructions = (
            "When taking screenshots, use this pattern so the image is shown inline:\n"
            "```python\n"
            "import pyautogui, matplotlib.pyplot as plt, pathlib, datetime\n"
            "shot = pyautogui.screenshot()\n"
            "save_dir = pathlib.Path('screenshots'); save_dir.mkdir(exist_ok=True)\n"
            "save_path = save_dir / f\"screenshot_{datetime.datetime.now().strftime('%Y%m%d_%H%M%S')}.png\"\n"
            "shot.save(save_path)\n"
            "plt.figure(figsize=(12,7)); plt.imshow(shot); plt.axis('off'); plt.tight_layout(); plt.show()\n"
            "```\n"
            "This saves the screenshot to the screenshots/ folder and sends it back to you so you can describe what you see."
        )
        return engine

    def run_prompt(self, user_text: str):
        if self._worker and self._worker.isRunning():
            return
        # Reset engine conversation so each task starts fresh
        self._engine.messages = []

        self._worker = _Worker(self._engine, user_text)
        self._worker.message_chunk.connect(self.message_chunk)
        self._worker.message_complete.connect(self.message_complete)
        self._worker.screenshot_taken.connect(self.screenshot_taken)
        self._worker.action_logged.connect(self.action_logged)
        self._worker.code_executing.connect(self.code_executing)
        self._worker.error_occurred.connect(self.error_occurred)
        self._worker.rate_limit_hit.connect(self.rate_limit_hit)
        self._worker.task_finished.connect(self._on_finished)
        self._worker.start()

    def stop(self):
        if self._worker and self._worker.isRunning():
            self._worker.requestInterruption()
            # Also set the engine's own stop_event if present
            if hasattr(self._engine, "stop_event"):
                self._engine.stop_event.set()

    def _on_finished(self):
        self.task_finished.emit()
        if self._worker:
            self._worker.quit()
            self._worker.wait(3000)

    @property
    def is_running(self) -> bool:
        return bool(self._worker and self._worker.isRunning())
