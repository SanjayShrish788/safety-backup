"""Chat panel — user and agent message bubbles with streaming support."""
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea, QSizePolicy,
)
from PyQt6.QtCore import Qt, QTimer, QPropertyAnimation, QEasingCurve, pyqtProperty
from PyQt6.QtGui import QColor


class _Bubble(QLabel):
    """A single message bubble."""

    def __init__(self, text: str, is_user: bool):
        super().__init__(text)
        self.is_user = is_user
        self.setWordWrap(True)
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)

        if is_user:
            self.setStyleSheet("""
                QLabel {
                    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
                        stop:0 #7c3aed, stop:1 #a855f7);
                    color: #ffffff;
                    border-radius: 14px;
                    border-bottom-right-radius: 3px;
                    padding: 10px 14px;
                    font-size: 13px;
                }
            """)
        else:
            self.setStyleSheet("""
                QLabel {
                    background-color: #1a1a1f;
                    color: #e4e4e7;
                    border: 1px solid #26262b;
                    border-radius: 14px;
                    border-bottom-left-radius: 3px;
                    padding: 10px 14px;
                    font-size: 13px;
                }
            """)


class _TypingIndicator(QWidget):
    """Three pulsing dots shown while the agent is thinking."""

    def __init__(self):
        super().__init__()
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 8, 10, 8)
        layout.setSpacing(6)

        self._dots = []
        for _ in range(3):
            dot = QLabel("●")
            dot.setStyleSheet("color: #7c3aed; font-size: 10px; background: transparent;")
            layout.addWidget(dot)
            self._dots.append(dot)

        layout.addStretch()
        self.setStyleSheet(
            "background-color: #1a1a1f; border: 1px solid #26262b; "
            "border-radius: 14px; border-bottom-left-radius: 3px;"
        )
        self.setFixedHeight(38)

        self._step = 0
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._pulse)
        self._timer.start(400)

    def _pulse(self):
        for i, dot in enumerate(self._dots):
            color = "#a855f7" if i == self._step % 3 else "#3a3a42"
            dot.setStyleSheet(f"color: {color}; font-size: 10px; background: transparent;")
        self._step += 1


class ChatPanel(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._last_agent_bubble: _Bubble | None = None
        self._typing_row: QWidget | None = None
        self._message_count = 0
        self._build_ui()

    def _build_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._scroll.setStyleSheet(
            "QScrollArea { border: none; background: transparent; }"
        )

        self._container = QWidget()
        self._container.setStyleSheet("background: transparent;")
        self._messages = QVBoxLayout(self._container)
        self._messages.setContentsMargins(4, 8, 4, 8)
        self._messages.setSpacing(10)
        self._messages.addWidget(self._build_empty_state(), stretch=1)
        self._messages.addStretch()

        self._scroll.setWidget(self._container)
        layout.addWidget(self._scroll)

    def _build_empty_state(self) -> QWidget:
        self._empty_state = QWidget()
        self._empty_state.setStyleSheet("background: transparent;")
        box = QVBoxLayout(self._empty_state)
        box.setContentsMargins(24, 24, 24, 24)
        box.setSpacing(8)
        box.addStretch()

        title = QLabel("👋 Hi, I'm AIDA")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("color: #e4e4e7; font-size: 24px; font-weight: 700;")

        prompt = QLabel("What can I help you with today?")
        prompt.setAlignment(Qt.AlignmentFlag.AlignCenter)
        prompt.setStyleSheet("color: #a0a0a8; font-size: 14px;")

        subtitle = QLabel("Try: 'Take a screenshot' or 'Open Notepad and type Hello'")
        subtitle.setAlignment(Qt.AlignmentFlag.AlignCenter)
        subtitle.setStyleSheet("color: #6b6b75; font-size: 12px;")

        box.addWidget(title)
        box.addWidget(prompt)
        box.addWidget(subtitle)
        box.addStretch()
        return self._empty_state

    def _hide_empty_state(self):
        if self._message_count == 0:
            self._empty_state.setVisible(False)
        self._message_count += 1

    def _scroll_to_bottom(self):
        QTimer.singleShot(50, lambda: self._scroll.verticalScrollBar().setValue(
            self._scroll.verticalScrollBar().maximum()
        ))

    def _make_row(self, bubble: QWidget, align_right: bool) -> QWidget:
        row = QWidget()
        row.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        bubble.setMaximumWidth(int(self._scroll.viewport().width() * (0.75 if align_right else 0.80)))
        if align_right:
            hl.addStretch()
            hl.addWidget(bubble)
        else:
            hl.addWidget(bubble)
            hl.addStretch()
        return row

    def add_user_message(self, text: str):
        """Add a right-aligned purple user bubble."""
        self._hide_empty_state()
        self._last_agent_bubble = None
        bubble = _Bubble(text, is_user=True)
        row = self._make_row(bubble, align_right=True)
        self._messages.insertWidget(self._messages.count() - 1, row)
        self._scroll_to_bottom()

    def add_agent_message(self, text: str = ""):
        """Add a left-aligned dark agent bubble and return it for streaming."""
        self._hide_empty_state()
        bubble = _Bubble(text, is_user=False)
        self._last_agent_bubble = bubble
        row = self._make_row(bubble, align_right=False)
        self._messages.insertWidget(self._messages.count() - 1, row)
        self._scroll_to_bottom()
        return bubble

    def append_to_last_agent_message(self, text: str):
        """Append streamed text to the current agent bubble."""
        if self._last_agent_bubble is None:
            self.add_agent_message(text)
        else:
            self._last_agent_bubble.setText(self._last_agent_bubble.text() + text)
            self._scroll_to_bottom()

    def show_typing_indicator(self):
        """Show the three-dot typing animation."""
        if self._typing_row is not None:
            return
        self._empty_state.setVisible(False)
        indicator = _TypingIndicator()
        self._typing_row = QWidget()
        self._typing_row.setStyleSheet("background: transparent;")
        hl = QHBoxLayout(self._typing_row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.addWidget(indicator)
        hl.addStretch()
        self._messages.insertWidget(self._messages.count() - 1, self._typing_row)
        self._scroll_to_bottom()

    def hide_typing_indicator(self):
        """Remove the typing indicator."""
        if self._typing_row is None:
            return
        self._typing_row.setParent(None)
        self._typing_row.deleteLater()
        self._typing_row = None

    def add_error_message(self, text: str):
        """Add a left-aligned amber error bubble."""
        self._hide_empty_state()
        self._last_agent_bubble = None
        bubble = QLabel(text)
        bubble.setWordWrap(True)
        bubble.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        bubble.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        bubble.setStyleSheet("""
            QLabel {
                background-color: #2a1f0a;
                color: #febc2e;
                border: 1px solid #5a3e10;
                border-radius: 14px;
                border-bottom-left-radius: 3px;
                padding: 10px 14px;
                font-size: 13px;
            }
        """)
        row = self._make_row(bubble, align_right=False)
        self._messages.insertWidget(self._messages.count() - 1, row)
        self._scroll_to_bottom()
