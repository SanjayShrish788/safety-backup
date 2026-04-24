"""Action log — timestamped, colour-coded event feed."""
from datetime import datetime
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QTextEdit
from PyQt6.QtGui import QTextCursor, QColor
from PyQt6.QtCore import Qt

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
        """Append one line: [HH:MM:SS] <icon> <message>."""
        icon, color = _ICONS.get(event_type, _ICONS["info"])
        timestamp = datetime.now().strftime("%H:%M:%S")

        cursor = self._text.textCursor()
        cursor.movePosition(QTextCursor.MoveOperation.End)

        # Timestamp — muted
        fmt_ts = self._text.currentCharFormat()
        fmt_ts.setForeground(QColor("#6b6b75"))
        cursor.setCharFormat(fmt_ts)
        cursor.insertText(f"[{timestamp}] ")

        # Icon — coloured
        fmt_icon = self._text.currentCharFormat()
        fmt_icon.setForeground(QColor(color))
        cursor.setCharFormat(fmt_icon)
        cursor.insertText(f"{icon} ")

        # Message — primary text
        fmt_msg = self._text.currentCharFormat()
        fmt_msg.setForeground(QColor("#e4e4e7"))
        cursor.setCharFormat(fmt_msg)
        cursor.insertText(f"{message}\n")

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
