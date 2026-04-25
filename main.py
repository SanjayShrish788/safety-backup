"""AIDA application entry point."""
import sys
import os
import pathlib
os.environ["QT_LOGGING_RULES"] = "qt.qpa.screen=false"
from PyQt6.QtWidgets import QApplication
from aida.gui.main_window import MainWindow


def load_stylesheet(app: QApplication) -> None:
    qss_path = pathlib.Path(__file__).parent / "aida" / "gui" / "styles.qss"
    app.setStyleSheet(qss_path.read_text(encoding="utf-8"))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AIDA")
    try:
        from aida.controller.browser_server import get_server

        get_server()
        print("Browser server started")
    except Exception as exc:
        print(f"Browser server failed to start: {exc}")
    load_stylesheet(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
