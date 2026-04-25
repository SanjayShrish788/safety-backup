"""Code execution confirmation dialog."""
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QPlainTextEdit,
    QVBoxLayout,
)


_RISK_COLORS = {
    "LOW": "#28c840",
    "MEDIUM": "#febc2e",
    "HIGH": "#ff5f57",
}


class CodeConfirmationDialog(QDialog):
    def __init__(self, code: str, risk: str, parent=None):
        super().__init__(parent)
        self.choice = "deny"
        self._code = code
        self._risk = risk
        self._build_ui()

    def _build_ui(self):
        color = _RISK_COLORS.get(self._risk, _RISK_COLORS["MEDIUM"])
        self.setWindowTitle("AIDA Code Confirmation")
        self.setModal(True)
        self.setMinimumWidth(560)
        self.setStyleSheet(
            f"""
            QDialog {{
                background-color: #141417;
                border: 2px solid {color};
                border-radius: 10px;
            }}
            QLabel {{
                color: #e4e4e7;
                background: transparent;
            }}
            QPlainTextEdit {{
                background-color: #0d0d0f;
                color: #e4e4e7;
                border: 1px solid #26262b;
                border-radius: 8px;
                font-family: "Cascadia Code", "Consolas", monospace;
                font-size: 12px;
                padding: 10px;
            }}
            QPushButton {{
                background-color: #1f1f26;
                color: #e4e4e7;
                border: 1px solid #3a3a42;
                border-radius: 8px;
                padding: 8px 14px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                border-color: #7c3aed;
            }}
            QPushButton#allowButton {{
                background-color: #1b3b26;
                border-color: #28c840;
            }}
            QPushButton#autoAllowButton {{
                background-color: #2b2140;
                border-color: #a855f7;
            }}
            QPushButton#denyButton {{
                background-color: #3b1d1d;
                border-color: #ff5f57;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        title = QLabel("AIDA wants to run code")
        title.setStyleSheet("font-size: 17px; font-weight: 700;")
        root.addWidget(title)

        code_box = QPlainTextEdit()
        code_box.setPlainText(self._code.strip())
        code_box.setReadOnly(True)
        code_box.setMinimumHeight(160)
        root.addWidget(code_box)

        risk = QLabel(f"Risk: {self._risk}")
        risk.setStyleSheet(f"color: {color}; font-weight: 700;")
        root.addWidget(risk)

        buttons = QHBoxLayout()
        buttons.addStretch()

        allow = QPushButton("Allow")
        allow.setObjectName("allowButton")
        allow.clicked.connect(lambda: self._finish("allow"))

        auto_allow = QPushButton("Auto-allow")
        auto_allow.setObjectName("autoAllowButton")
        auto_allow.clicked.connect(lambda: self._finish("auto_allow"))

        deny = QPushButton("Deny")
        deny.setObjectName("denyButton")
        deny.clicked.connect(lambda: self._finish("deny"))

        buttons.addWidget(allow)
        buttons.addWidget(auto_allow)
        buttons.addWidget(deny)
        root.addLayout(buttons)

        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

    def _finish(self, choice: str):
        self.choice = choice
        self.accept()
