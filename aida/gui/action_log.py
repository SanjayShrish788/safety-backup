"""Action log — timestamped, colour-coded event feed."""
from datetime import datetime
import html
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from PyQt6.QtGui import QTextCursor

_MAX_ENTRIES = 500

_ICONS = {
    "success":  ("✓", "#28c840"),
    "action":   ("→", "#a855f7"),
    "thinking": ("●", "#febc2e"),
    "error":    ("✗", "#ff5f57"),
    "info":     ("·", "#a0a0a8"),
}


class ActionLog(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._entry_count = 0
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)

        self._text = QTextEdit()
        self._text.setReadOnly(True)
        self._text.setLineWrapMode(QTextEdit.LineWrapMode.NoWrap)
        self._text.setStyleSheet("""
            QTextEdit {
                background-color: #0d0d0f;
                color: #e4e4e7;
                border: none;
                font-family: "Cascadia Code", "Consolas", monospace;
                font-size: 12px;
                padding: 4px;
            }
        """)
        layout.addWidget(self._text)

    def log(self, event_type: str, message: str):
        """Append one visual entry: [HH:MM:SS] <icon> <message>."""
        icon, color = _ICONS.get(event_type, _ICONS["info"])
        timestamp = datetime.now().strftime("%H:%M:%S")
        escaped = html.escape(message)
        is_code_like = (
            message.startswith(("Code:", "Output:", "Error detail:"))
            or "\n" in message
        )
        font = '"Cascadia Code", "Consolas", monospace' if is_code_like else '"Segoe UI", sans-serif'

        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)
        cursor.insertHtml(
            f"""
            <div style="border-left: 3px solid {color}; padding: 5px 0 5px 8px; margin: 3px 0;">
              <span style="color:#6b6b75; font-family:'Cascadia Code','Consolas',monospace;">[{timestamp}]</span>
              <span style="color:{color}; font-family:'Cascadia Code','Consolas',monospace;"> {icon} </span>
              <span style="color:#e4e4e7; font-family:{font}; white-space:pre-wrap;">{escaped}</span>
            </div>
            """
        )
        cursor.insertBlock()

        self._text.setTextCursor(cursor)
        self._text.ensureCursorVisible()

        # Trim old entries
        self._entry_count += 1
        if self._entry_count > _MAX_ENTRIES:
            self._trim()

    def _trim(self):
        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.Start)
        cursor.movePosition(
            QTextCursor.MoveOperation.Down,
            QTextCursor.MoveMode.KeepAnchor,
            50,
        )
        cursor.removeSelectedText()
        self._entry_count -= 50

    def clear(self):
        self._text.clear()
        self._entry_count = 0
