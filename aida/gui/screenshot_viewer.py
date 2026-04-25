"""Live screenshot preview panel."""
import base64
import pathlib
from PyQt6.QtWidgets import QWidget, QLabel, QVBoxLayout, QHBoxLayout
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QPixmap


class ScreenshotViewer(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._live_timeout: QTimer | None = None
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # Wrapper so we can overlay the LIVE badge
        wrapper = QWidget()
        wrapper.setStyleSheet("background: transparent;")
        root.addWidget(wrapper)

        # Image label — fills the wrapper
        self._image_label = QLabel()
        self._image_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._image_label.setMinimumSize(1, 1)
        self._image_label.setStyleSheet(
            "background-color: #0d0d0f; color: #3a3a42; font-size: 13px;"
        )
        self._image_label.setText("No screenshot yet")

        # LIVE badge
        self._live_badge = QLabel("● LIVE")
        self._live_badge.setStyleSheet(
            "background-color: #ff5f57; color: #ffffff; "
            "font-size: 10px; font-weight: 700; "
            "border-radius: 8px; padding: 2px 8px;"
        )
        self._live_badge.setVisible(False)

        # Stack badge over image using a layout trick
        wrapper_layout = QVBoxLayout(wrapper)
        wrapper_layout.setContentsMargins(0, 0, 0, 0)
        wrapper_layout.addWidget(self._image_label)

        # Float badge top-right with an overlay widget
        self._badge_overlay = QWidget(wrapper)
        self._badge_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        badge_row = QHBoxLayout(self._badge_overlay)
        badge_row.setContentsMargins(0, 6, 8, 0)
        badge_row.addStretch()
        badge_row.addWidget(self._live_badge)

        self._pixmap: QPixmap | None = None

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._badge_overlay.setGeometry(self._image_label.geometry())
        if self._pixmap:
            self._show_pixmap(self._pixmap)

    def update_screenshot(self, source):
        """Accept a QPixmap or a file path string/Path."""
        if isinstance(source, QPixmap):
            self._pixmap = source
        elif isinstance(source, str):
            pixmap = QPixmap()
            try:
                data = base64.b64decode(source)
                if pixmap.loadFromData(data):
                    self._pixmap = pixmap
                else:
                    self._pixmap = QPixmap(str(source))
            except Exception:
                self._pixmap = QPixmap(str(source))
        else:
            self._pixmap = QPixmap(str(source))

        self._show_pixmap(self._pixmap)
        self._flash_live()

    def _show_pixmap(self, pixmap: QPixmap):
        scaled = pixmap.scaled(
            self._image_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        self._image_label.setPixmap(scaled)

    def _flash_live(self):
        self._live_badge.setVisible(True)
        if self._live_timeout:
            self._live_timeout.stop()
        self._live_timeout = QTimer(self)
        self._live_timeout.setSingleShot(True)
        self._live_timeout.timeout.connect(lambda: self._live_badge.setVisible(False))
        self._live_timeout.start(2000)
