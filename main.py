"""AIDA application entry point."""
import sys
import os
import pathlib
import threading
os.environ["QT_LOGGING_RULES"] = "qt.qpa.screen=false"
from PyQt6.QtWidgets import QApplication
from aida.gui.main_window import MainWindow


def load_stylesheet(app: QApplication) -> None:
    qss_path = pathlib.Path(__file__).parent / "aida" / "gui" / "styles.qss"
    app.setStyleSheet(qss_path.read_text(encoding="utf-8"))


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("AIDA")

    def start_browser_server():
        try:
            from aida.controller.vision_browser import get_server

            server = get_server()
            print(
                "Browser server ready - "
                f"Extension connected: {server.is_connected()}"
            )
        except Exception as e:
            print(f"Browser server error: {e}")

    browser_thread = threading.Thread(
        target=start_browser_server,
        daemon=True,
    )
    browser_thread.start()

    load_stylesheet(app)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
