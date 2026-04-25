"""AgentController — runs the engine in a QThread and bridges to the GUI via signals."""
import base64
import os
import pathlib
import re
import threading

from PyQt6.QtCore import QObject, QThread, pyqtSignal
from PyQt6.QtGui import QPixmap

from dotenv import load_dotenv

load_dotenv()


class _Worker(QThread):
    """Runs one engine chat call and emits typed signals for each chunk."""

    message_started  = pyqtSignal()
    message_chunk    = pyqtSignal(str)
    message_complete = pyqtSignal()
    screenshot_taken = pyqtSignal(QPixmap)
    action_logged    = pyqtSignal(str, str)   # (event_type, message)
    code_executing   = pyqtSignal(str)         # code text
    confirmation_requested = pyqtSignal(str, str, str)  # language, code, risk
    ask_user_requested = pyqtSignal(str)
    browser_task_requested = pyqtSignal(str)
    error_occurred   = pyqtSignal(str)
    rate_limit_hit   = pyqtSignal()
    task_finished    = pyqtSignal()

    def __init__(self, engine, prompt: str):
        super().__init__()
        self._engine = engine
        self._prompt = prompt
        self._confirmation_event = threading.Event()
        self._confirmation_choice = "deny"
        self._assistant_buffer = ""
        self._pending_message_started = False

    def run(self):
        try:
            self.action_logged.emit("thinking", "Sending prompt to LLM...")
            stream = self._engine.chat(
                message=self._prompt,
                display=False,
                stream=True,
            )
            for chunk in stream:
                if self.isInterruptionRequested():
                    break
                if self._handle(chunk) is False:
                    break
        except Exception as exc:
            self._handle_error(exc)
        finally:
            self.task_finished.emit()

    def _handle(self, chunk: dict) -> bool:
        role    = chunk.get("role", "")
        ctype   = chunk.get("type", "")
        content = chunk.get("content", "")
        start   = chunk.get("start", False)
        end     = chunk.get("end",   False)

        if role == "computer" and ctype == "confirmation":
            code_info = content if isinstance(content, dict) else {}
            language = str(code_info.get("format", "code"))
            code = str(code_info.get("content", ""))
            risk = classify_code_risk(code)
            self.action_logged.emit("thinking", f"Awaiting approval ({risk} risk)")
            self._confirmation_event.clear()
            self._confirmation_choice = "deny"
            self.confirmation_requested.emit(language, code, risk)
            self._confirmation_event.wait()

            if self._confirmation_choice == "auto_allow":
                self._engine.auto_run = True
                self.action_logged.emit("success", "Code approved; auto-allow enabled")
                return True
            if self._confirmation_choice == "allow":
                self.action_logged.emit("success", "Code approved")
                return True

            self.action_logged.emit("error", "Code execution denied")
            self.error_occurred.emit("Code execution denied.")
            self.requestInterruption()
            if hasattr(self._engine, "stop_event"):
                self._engine.stop_event.set()
            return False

        # ── Code being written ───────────────────────────────────────────────
        if role == "assistant" and ctype == "code":
            if start:
                self.action_logged.emit("action", "Writing code...")

        # ── Code output / result ─────────────────────────────────────────────
        elif role == "computer" and ctype == "console":
            stripped = "" if content is None else str(content).strip()
            if "ASK_USER:" in stripped:
                question = stripped.split("ASK_USER:", 1)[1].strip()
                self.ask_user_requested.emit(question)
                return True
            if stripped and stripped not in ("None", "1"):
                self.action_logged.emit("success", f"Output: {stripped}")

        # ── Agent text response — route to chat panel ────────────────────────
        elif role == "assistant" and ctype == "message":
            if start:
                self._assistant_buffer = ""
                self._pending_message_started = True
            elif end:
                stripped = self._assistant_buffer.strip()
                if stripped.startswith("BROWSER_TASK:"):
                    task = stripped.split("BROWSER_TASK:", 1)[1].strip()
                    self.browser_task_requested.emit(task)
                    return False
                if self._pending_message_started:
                    self.message_started.emit()
                    if self._assistant_buffer:
                        self.message_chunk.emit(self._assistant_buffer)
                self._pending_message_started = False
                self.message_complete.emit()
            elif content:
                self._assistant_buffer += str(content)
                stripped = self._assistant_buffer.strip()
                if stripped.startswith("BROWSER_TASK:"):
                    return True
                if self._pending_message_started:
                    self.message_started.emit()
                    self._pending_message_started = False
                    if self._assistant_buffer:
                        self.message_chunk.emit(self._assistant_buffer)
                        self._assistant_buffer = ""
                else:
                    self.message_chunk.emit(str(content))

        # ── Screenshot ───────────────────────────────────────────────────────
        elif role == "computer" and ctype == "image":
            pixmap = self._to_pixmap(chunk.get("format", ""), str(content or ""))
            if pixmap and not pixmap.isNull():
                self.action_logged.emit("action", "Screenshot captured")
                self.screenshot_taken.emit(pixmap)

        return True

    def resolve_confirmation(self, choice: str):
        self._confirmation_choice = choice
        self._confirmation_event.set()

    def _get_clean_error_message(self, exc: Exception) -> str:
        error_str = str(exc).lower()

        if ("ratelimit" in error_str or "rate_limit" in error_str
                or "429" in error_str or "resource_exhausted" in error_str
                or "quota" in error_str):
            return "⚠ Rate limit reached. Please wait or try another model in Settings."

        if "midstream" in error_str or "fallback" in error_str:
            return "⚠ Rate limit reached. Please wait or try another model in Settings."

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

    @staticmethod
    def _to_pixmap(fmt: str, content: str) -> QPixmap | None:
        try:
            if "base64" in fmt:
                data = base64.b64decode(content)
                pixmap = QPixmap()
                pixmap.loadFromData(data)
                return pixmap
            p = pathlib.Path(content)
            if p.exists():
                return QPixmap(str(p))
        except Exception:
            pass
        return None


class AgentController(QObject):
    """Public API consumed by MainWindow."""

    message_started  = pyqtSignal()
    message_chunk    = pyqtSignal(str)
    message_complete = pyqtSignal()
    screenshot_taken = pyqtSignal(QPixmap)
    action_logged    = pyqtSignal(str, str)
    code_executing   = pyqtSignal(str)
    confirmation_requested = pyqtSignal(str, str, str)
    ask_user_requested = pyqtSignal(str)
    browser_task_requested = pyqtSignal(str)
    error_occurred   = pyqtSignal(str)
    rate_limit_hit   = pyqtSignal()
    task_finished    = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._worker: _Worker | None = None
        self._engine = self._make_engine()
        self.vision_agent = self._make_vision_agent()

    def _make_engine(self):
        from aida.engine.core import OpenInterpreter
        engine = OpenInterpreter(
            auto_run=False,
            disable_telemetry=True,
            conversation_history=False,
        )
        engine.llm.model = os.getenv("AIDA_MODEL", "gpt-4o-mini")
        if engine.llm.model.startswith("gemini/"):
            engine.llm.api_key = os.getenv("GEMINI_API_KEY", "")
        else:
            engine.llm.api_key = os.getenv("OPENAI_API_KEY", "")
        engine.llm.supports_vision = True
        engine.computer.emit_images = True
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

    def _make_vision_agent(self):
        from aida.controller.vision_browser_agent import VisionBrowserAgent

        return VisionBrowserAgent()

    def run_prompt(self, user_text: str, reset_history: bool = True):
        if self._worker and self._worker.isRunning():
            return
        if self.vision_agent._running:
            return
        if is_browser_task(user_text):
            if not self.vision_agent.is_browser_connected():
                self.error_occurred.emit(
                    "Please install AIDA Bridge extension in Edge. Check INSTALL_EXTENSION.md for instructions."
                )
                self.task_finished.emit()
                return
            self.browser_task_requested.emit(user_text)
            self.task_finished.emit()
            return
        if reset_history:
            self._engine.messages = []

        self._worker = _Worker(self._engine, user_text)
        self._worker.message_started.connect(self.message_started)
        self._worker.message_chunk.connect(self.message_chunk)
        self._worker.message_complete.connect(self.message_complete)
        self._worker.screenshot_taken.connect(self.screenshot_taken)
        self._worker.action_logged.connect(self.action_logged)
        self._worker.code_executing.connect(self.code_executing)
        self._worker.confirmation_requested.connect(self.confirmation_requested)
        self._worker.ask_user_requested.connect(self.ask_user_requested)
        self._worker.browser_task_requested.connect(self.browser_task_requested)
        self._worker.error_occurred.connect(self.error_occurred)
        self._worker.rate_limit_hit.connect(self.rate_limit_hit)
        self._worker.task_finished.connect(self._on_finished)
        self._worker.start()

    def stop(self):
        if self._worker and self._worker.isRunning():
            self._worker.requestInterruption()
            self._worker.resolve_confirmation("deny")
            if hasattr(self._engine, "stop_event"):
                self._engine.stop_event.set()
        if self.vision_agent._running:
            self.vision_agent.stop()

    def resolve_confirmation(self, choice: str):
        if self._worker:
            self._worker.resolve_confirmation(choice)

    def _on_finished(self):
        self.task_finished.emit()
        if self._worker:
            self._worker.quit()
            self._worker.wait(3000)

    @property
    def is_running(self) -> bool:
        return bool(
            (self._worker and self._worker.isRunning())
            or self.vision_agent._running
        )


def classify_code_risk(code: str) -> str:
    lowered = code.lower()

    high_patterns = (
        "shutil.rmtree",
        "os.remove",
        "os.rmdir",
        ".unlink(",
        "remove-item",
        "del /",
        "deletefile",
        "requests.post",
        "requests.put",
        "requests.patch",
        "requests.delete",
        "httpx.post",
        "httpx.put",
        "ftp",
        "scp ",
    )
    if any(pattern in lowered for pattern in high_patterns):
        return "HIGH"

    medium_patterns = (
        "open(",
        "write_text",
        "write_bytes",
        ".write(",
        "mkdir",
        "rename(",
        "replace(",
        "shutil.move",
        "shutil.copy",
        "pyautogui.click",
        "pyautogui.write",
        "pyautogui.typewrite",
        "pyautogui.press",
        "pyautogui.hotkey",
        "pyautogui.move",
        "keyboard.",
        "mouse.",
    )
    if any(pattern in lowered for pattern in medium_patterns):
        return "MEDIUM"

    return "LOW"


_BROWSER_PATTERNS = (
    "open browser",
    "go to",
    "search on",
    "open google",
    "open youtube",
    "open gmail",
    "find on",
    "browse to",
    "visit",
    "check email",
    "my gmail",
    "open edge",
)


def is_browser_task(text: str) -> bool:
    lowered = text.lower()
    if any(pattern in lowered for pattern in _BROWSER_PATTERNS):
        return True
    return bool(re.search(r"\b[\w-]+\.(com|org|net|io)\b", lowered))
