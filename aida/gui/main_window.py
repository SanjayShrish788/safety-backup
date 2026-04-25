"""Main application window."""
import qtawesome as qta
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout,
    QSplitter, QLabel, QPushButton, QTextEdit, QFrame,
)
from PyQt6.QtCore import Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QKeySequence, QShortcut

from aida.gui.chat_panel import ChatPanel
from aida.gui.screenshot_viewer import ScreenshotViewer
from aida.gui.action_log import ActionLog
from aida.controller.agent_controller import AgentController

_MODEL_SHORT_NAMES = {
    "gpt-4o-mini":               "GPT-4o Mini",
    "gpt-4o":                    "GPT-4o",
    "gpt-4.1-mini":              "GPT-4.1 Mini",
    "gemini/gemini-2.5-flash":   "Gemini 2.5 Flash",
}


class PromptInput(QTextEdit):
    submitted = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if event.modifiers() & Qt.KeyboardModifier.ShiftModifier:
                super().keyPressEvent(event)
                return
            self.submitted.emit()
            return
        super().keyPressEvent(event)


def _section_label(text: str) -> QLabel:
    lbl = QLabel(text)
    lbl.setObjectName("sectionLabel")
    return lbl


def _panel(section_text: str) -> tuple[QFrame, QVBoxLayout]:
    """Returns (frame, inner_layout)."""
    frame = QFrame()
    frame.setFrameShape(QFrame.Shape.NoFrame)
    frame.setStyleSheet(
        "QFrame { background-color: #141417; border: 1px solid #26262b; border-radius: 10px; }"
    )
    outer = QVBoxLayout(frame)
    outer.setContentsMargins(12, 10, 12, 12)
    outer.setSpacing(8)
    outer.addWidget(_section_label(section_text))
    inner = QVBoxLayout()
    inner.setContentsMargins(0, 0, 0, 0)
    outer.addLayout(inner)
    return frame, inner


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AIDA — AI-Powered Intelligent Desktop Agent")
        self.resize(1200, 800)
        self._center()
        self._build_ui()
        self._build_controller()
        self._build_shortcuts()
        self._reset_controls()  # sync status pill with engine's initial model

    def _center(self):
        geo = self.screen().availableGeometry()
        self.move((geo.width() - 1200) // 2, (geo.height() - 800) // 2)

    # ── Controller setup ──────────────────────────────────────────────────
    def _build_controller(self):
        self.controller = AgentController(self)
        self.controller.message_chunk.connect(self._on_message_chunk)
        self.controller.message_complete.connect(self._on_message_complete)
        self.controller.screenshot_taken.connect(self.screenshot_viewer.update_screenshot)
        self.controller.action_logged.connect(self.action_log.log)
        self.controller.code_executing.connect(
            lambda code: self.action_log.log("action", f"Code: {code[:80].strip()}…")
        )
        self.controller.confirmation_requested.connect(self._on_confirmation_requested)
        self.controller.message_started.connect(self._on_message_started)
        self.controller.error_occurred.connect(self._on_error)
        self.controller.rate_limit_hit.connect(self._on_rate_limit)
        self.controller.task_finished.connect(self._on_task_finished)

        self._cooldown_timer = QTimer(self)
        self._cooldown_timer.setInterval(1000)
        self._cooldown_timer.timeout.connect(self._tick_cooldown)
        self._cooldown_remaining = 0

    # ── UI build ──────────────────────────────────────────────────────────
    def _build_ui(self):
        root = QWidget()
        root.setStyleSheet("background-color: #0d0d0f;")
        self.setCentralWidget(root)

        layout = QVBoxLayout(root)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(8)

        layout.addWidget(self._build_topbar())
        layout.addWidget(self._build_main_area(), stretch=1)
        layout.addWidget(self._build_bottombar())

    def _build_shortcuts(self):
        stop_shortcut = QShortcut(QKeySequence("Esc"), self)
        stop_shortcut.activated.connect(self._on_stop)

        settings_shortcut = QShortcut(QKeySequence("Ctrl+,"), self)
        settings_shortcut.activated.connect(self._open_settings)

    def _build_topbar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(44)
        bar.setStyleSheet("background-color: #141417; border-radius: 10px;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(16, 0, 12, 0)
        layout.setSpacing(10)

        title = QLabel("AIDA")
        title.setStyleSheet(
            "font-size: 16px; font-weight: 700; color: #e4e4e7; background: transparent;"
        )

        self.status_pill = QLabel("● GPT-4o Mini · ready")
        self.status_pill.setObjectName("statusPill")
        self.status_pill.setStyleSheet(
            "QLabel { color: #28c840; background-color: #141417; "
            "border: 1px solid #26262b; border-radius: 12px; "
            "padding: 4px 12px; font-size: 12px; }"
        )

        self.settings_btn = QPushButton()
        self.settings_btn.setObjectName("iconButton")
        self.settings_btn.setIcon(qta.icon("fa5s.cog", color="#a0a0a8"))
        self.settings_btn.setFixedSize(34, 34)
        self.settings_btn.setToolTip("Settings")
        self.settings_btn.clicked.connect(self._open_settings)

        layout.addWidget(title)
        layout.addStretch()
        layout.addWidget(self.status_pill)
        layout.addWidget(self.settings_btn)
        return bar

    def _build_main_area(self) -> QSplitter:
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(6)
        splitter.setStyleSheet("QSplitter::handle { background: #26262b; }")

        self.chat_frame, self.chat_layout = _panel("CHAT")
        self.chat_panel = ChatPanel()
        self.chat_layout.addWidget(self.chat_panel)

        right_splitter = QSplitter(Qt.Orientation.Vertical)
        right_splitter.setHandleWidth(6)
        right_splitter.setStyleSheet("QSplitter::handle { background: #26262b; }")

        self.screen_frame, self.screen_layout = _panel("LIVE SCREEN")
        self.screenshot_viewer = ScreenshotViewer()
        self.screen_layout.addWidget(self.screenshot_viewer)

        self.log_frame, self.log_layout = _panel("ACTION LOG")
        self.action_log = ActionLog()
        self.log_layout.addWidget(self.action_log)

        right_splitter.addWidget(self.screen_frame)
        right_splitter.addWidget(self.log_frame)
        right_splitter.setSizes([340, 220])

        splitter.addWidget(self.chat_frame)
        splitter.addWidget(right_splitter)
        splitter.setSizes([580, 580])
        return splitter

    def _build_bottombar(self) -> QWidget:
        bar = QWidget()
        bar.setFixedHeight(104)
        bar.setStyleSheet("background-color: #141417; border-radius: 10px;")
        layout = QVBoxLayout(bar)
        layout.setContentsMargins(12, 8, 12, 8)
        layout.setSpacing(8)

        quick_row = QHBoxLayout()
        quick_row.setSpacing(8)
        for label, command in [
            ("📸 Screenshot", "Take a screenshot and describe what you see"),
            ("📝 Notepad", "Open Notepad and type 'Hello from AIDA'"),
            ("🖥️ System Info", "Show my system information"),
            ("📂 Desktop Files", "List all files on my Desktop"),
            ("⏰ Current Time", "What's the current time and date?"),
        ]:
            btn = QPushButton(label)
            btn.setObjectName("quickCommandButton")
            btn.setFixedHeight(28)
            btn.clicked.connect(lambda checked=False, text=command: self._run_demo_command(text))
            quick_row.addWidget(btn)
        quick_row.addStretch()

        input_row = QHBoxLayout()
        input_row.setSpacing(8)

        self.input_field = PromptInput()
        self.input_field.setPlaceholderText("Type a command…")
        self.input_field.setFixedHeight(44)
        self.input_field.setStyleSheet(
            "QTextEdit { background-color: #1a1a1f; color: #e4e4e7; "
            "border: 1px solid #3a3a42; border-radius: 10px; padding: 8px 14px; font-size: 13px; }"
            "QTextEdit:focus { border-color: #7c3aed; }"
        )
        self.input_field.submitted.connect(self._on_run)

        self.run_btn = QPushButton("▶  Run")
        self.run_btn.setObjectName("runButton")
        self.run_btn.setFixedHeight(38)
        self.run_btn.setMinimumWidth(90)
        self.run_btn.clicked.connect(self._on_run)

        self.stop_btn = QPushButton("■  Stop")
        self.stop_btn.setObjectName("stopButton")
        self.stop_btn.setFixedHeight(38)
        self.stop_btn.setMinimumWidth(80)
        self.stop_btn.setEnabled(False)
        self.stop_btn.clicked.connect(self._on_stop)

        input_row.addWidget(self.input_field, stretch=1)
        input_row.addWidget(self.run_btn)
        input_row.addWidget(self.stop_btn)

        layout.addLayout(quick_row)
        layout.addLayout(input_row)
        return bar

    # ── Slots ─────────────────────────────────────────────────────────────
    def _on_run(self):
        text = self.input_field.toPlainText().strip()
        if not text or self.controller.is_running:
            return

        self.input_field.clear()
        self.chat_panel.add_user_message(text)
        self.chat_panel.show_typing_indicator()
        self.action_log.log("action", f"Task: {text}")

        self.run_btn.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self._set_status("● Running…", "#febc2e")

        self.controller.run_prompt(text)

    def _on_stop(self):
        if not self.controller.is_running:
            return
        self.controller.stop()
        self.chat_panel.hide_typing_indicator()
        self.action_log.log("error", "Task stopped by user")
        self._reset_controls()

    def _run_demo_command(self, text: str):
        if self.controller.is_running:
            return
        self.input_field.setPlainText(text)
        self._on_run()

    def _on_message_started(self):
        self.chat_panel.hide_typing_indicator()
        self.chat_panel.add_agent_message("")

    def _on_message_chunk(self, text: str):
        self.chat_panel.append_to_last_agent_message(text)

    def _on_message_complete(self):
        pass

    def _on_task_finished(self):
        self.chat_panel.hide_typing_indicator()
        self._reset_controls()
        self.action_log.log("success", "Task complete")

    def _on_error(self, message: str):
        self.chat_panel.hide_typing_indicator()
        self.chat_panel.add_error_message(message)

    def _on_rate_limit(self):
        self.action_log.log("error", "Rate limit — 30s cooldown suggested")
        self._cooldown_remaining = 30
        self.run_btn.setEnabled(False)
        self._set_status(f"⏳ Rate limited — wait {self._cooldown_remaining}s", "#febc2e")
        self._cooldown_timer.start()

    def _tick_cooldown(self):
        self._cooldown_remaining -= 1
        if self._cooldown_remaining <= 0:
            self._cooldown_timer.stop()
            self._reset_controls()
        else:
            self._set_status(f"⏳ Rate limited — wait {self._cooldown_remaining}s", "#febc2e")

    def _reset_controls(self):
        self.run_btn.setEnabled(True)
        self.stop_btn.setEnabled(False)
        model_id = self.controller._engine.llm.model
        name = _MODEL_SHORT_NAMES.get(model_id, model_id.split("/")[-1])
        self._set_status(f"● {name} · ready", "#28c840")

    def _set_status(self, text: str, color: str):
        self.status_pill.setText(text)
        self.status_pill.setStyleSheet(
            f"QLabel {{ color: {color}; background-color: #141417; "
            f"border: 1px solid #26262b; border-radius: 12px; "
            f"padding: 4px 12px; font-size: 12px; }}"
        )

    def _open_settings(self):
        from aida.gui.settings_dialog import SettingsDialog
        dlg = SettingsDialog(self)
        if dlg.exec():
            self._apply_settings(dlg.get_values())

    def _on_confirmation_requested(self, language: str, code: str, risk: str):
        from aida.gui.confirmation_dialog import CodeConfirmationDialog

        dlg = CodeConfirmationDialog(code, risk, self)
        dlg.exec()
        self.controller.resolve_confirmation(dlg.choice)

    def _apply_settings(self, values: dict):
        if values.get("api_key"):
            self.controller._engine.llm.api_key = values["api_key"]
        if values.get("model"):
            self.controller._engine.llm.model = values["model"]
            model_id = values["model"]
            name = _MODEL_SHORT_NAMES.get(model_id, model_id.split("/")[-1])
            if not self.controller.is_running:
                self._set_status(f"● {name} · ready", "#28c840")
            self.action_log.log("action", f"Model → {name}")
        self.controller._engine.auto_run = values.get("auto_run", True)
