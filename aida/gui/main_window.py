"""Main application window."""
from PyQt6.QtWidgets import QMainWindow, QWidget
from PyQt6.QtCore import Qt


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("AIDA — AI-Powered Intelligent Desktop Agent")
        self.resize(1200, 800)
        self._center()

        central = QWidget()
        central.setStyleSheet("background-color: #1e1e1e;")
        self.setCentralWidget(central)

    def _center(self):
        screen = self.screen().availableGeometry()
        x = (screen.width() - 1200) // 2
        y = (screen.height() - 800) // 2
        self.move(x, y)
