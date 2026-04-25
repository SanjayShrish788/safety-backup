"""Settings dialog: API key, model selector, auto-run toggle."""
import pathlib
from PyQt6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QComboBox, QCheckBox, QFrame, QMessageBox,
)
from PyQt6.QtCore import Qt
from dotenv import load_dotenv, set_key
import os

load_dotenv()

_ENV_PATH = pathlib.Path(__file__).resolve().parents[2] / ".env"

_MODELS = [
    ("GPT-4o Mini (recommended)",  "gpt-4o-mini"),
    ("GPT-4o (most capable)",      "gpt-4o"),
    ("GPT-4.1 Mini (latest)",      "gpt-4.1-mini"),
    ("Gemini 2.5 Flash (Google)",  "gemini/gemini-2.5-flash"),
]

_BROWSERS = [
    ("Chromium (built-in)", "chromium"),
    ("Google Chrome", "chrome"),
    ("Microsoft Edge", "edge"),
]

_GEMMA_IDS: set[str] = set()   # no experimental-warning models currently

_GEMMA_WARNING = ""


def _mask_key(api_key: str) -> str:
    if len(api_key) <= 8:
        return "Current: ********"
    return f"Current: {api_key[:8]}..."


class SettingsDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("AIDA Settings")
        self.setMinimumWidth(460)
        self.setModal(True)
        self._build_ui()
        self._load_current()

    def _build_ui(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(24, 24, 24, 24)
        root.setSpacing(20)

        # Title
        title = QLabel("Settings")
        title.setStyleSheet("font-size: 16px; font-weight: 700; color: #e4e4e7;")
        root.addWidget(title)

        root.addWidget(self._divider())

        # API Key
        root.addWidget(self._field_label("API Key"))
        self._api_key = QLineEdit()
        self._api_key.setEchoMode(QLineEdit.EchoMode.Password)
        self._api_key.setPlaceholderText("sk-… (OpenAI) or AIza… (Google)")
        self._api_key.setFixedHeight(38)
        self._api_key.returnPressed.connect(self._save)
        root.addWidget(self._api_key)

        api_hint = QLabel("OpenAI key (sk-…) or Google AI key (AIza…)")
        api_hint.setStyleSheet("color: #6b6b75; font-size: 11px;")
        root.addWidget(api_hint)

        self._masked_key = QLabel("")
        self._masked_key.setStyleSheet("color: #6b6b75; font-size: 11px;")
        root.addWidget(self._masked_key)

        # Model
        root.addWidget(self._field_label("Model"))
        self._model = QComboBox()
        self._model.setFixedHeight(38)
        for label, _ in _MODELS:
            self._model.addItem(label)
        self._model.currentIndexChanged.connect(self._on_model_changed)
        root.addWidget(self._model)

        # Browser Settings
        root.addWidget(self._field_label("Browser Settings"))
        self._browser = QComboBox()
        self._browser.setFixedHeight(38)
        for label, _ in _BROWSERS:
            self._browser.addItem(label)
        root.addWidget(self._browser)

        # Gemma warning label (hidden by default)
        self._gemma_warn = QLabel(_GEMMA_WARNING)
        self._gemma_warn.setWordWrap(True)
        self._gemma_warn.setStyleSheet(
            "color: #febc2e; font-size: 11px; "
            "background-color: #2a1f0a; border: 1px solid #5a3e10; "
            "border-radius: 6px; padding: 6px 10px;"
        )
        self._gemma_warn.setVisible(False)
        root.addWidget(self._gemma_warn)

        # Auto-run
        self._auto_run = QCheckBox("Auto-run code without confirmation  (risky — disable for demos)")
        self._auto_run.setStyleSheet("color: #a0a0a8; font-size: 12px;")
        root.addWidget(self._auto_run)

        root.addWidget(self._divider())

        # Buttons
        btn_row = QHBoxLayout()
        btn_row.setSpacing(10)
        cancel_btn = QPushButton("Cancel")
        cancel_btn.setFixedHeight(36)
        cancel_btn.clicked.connect(self.reject)

        test_btn = QPushButton("Test Connection")
        test_btn.setFixedHeight(36)
        test_btn.clicked.connect(self._test_connection)

        save_btn = QPushButton("Save")
        save_btn.setObjectName("runButton")
        save_btn.setFixedHeight(36)
        save_btn.setMinimumWidth(90)
        save_btn.clicked.connect(self._save)

        btn_row.addStretch()
        btn_row.addWidget(test_btn)
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(save_btn)
        root.addLayout(btn_row)

    def _on_model_changed(self, index: int):
        model_id = _MODELS[index][1]
        self._gemma_warn.setVisible(model_id in _GEMMA_IDS)

    def _load_current(self):
        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("GEMINI_API_KEY", "")
        self._api_key.setText(api_key)
        self._masked_key.setText(_mask_key(api_key) if api_key else "No API key saved")
        current_model = os.getenv("AIDA_MODEL", "gpt-4o-mini")
        matched = False
        for i, (_, model_id) in enumerate(_MODELS):
            if model_id == current_model:
                self._model.setCurrentIndex(i)
                matched = True
                break
        if not matched:
            self._model.setCurrentIndex(0)  # fall back to GPT-4o Mini
        self._on_model_changed(self._model.currentIndex())

        current_browser = os.getenv("AIDA_BROWSER", "chromium")
        for i, (_, browser_id) in enumerate(_BROWSERS):
            if browser_id == current_browser:
                self._browser.setCurrentIndex(i)
                break

        auto_run = os.getenv("AIDA_AUTO_RUN", "false").lower() == "true"
        self._auto_run.setChecked(auto_run)

    def _save(self):
        api_key  = self._api_key.text().strip()
        model_id = _MODELS[self._model.currentIndex()][1]
        browser_id = _BROWSERS[self._browser.currentIndex()][1]
        auto_run = "true" if self._auto_run.isChecked() else "false"

        env = str(_ENV_PATH)
        if api_key:
            if api_key.startswith("sk-"):
                set_key(env, "OPENAI_API_KEY", api_key)
            else:
                set_key(env, "GEMINI_API_KEY", api_key)
        set_key(env, "AIDA_MODEL",    model_id)
        set_key(env, "AIDA_BROWSER",  browser_id)
        set_key(env, "AIDA_AUTO_RUN", auto_run)
        os.environ["AIDA_BROWSER"] = browser_id
        self.accept()

    def _test_connection(self):
        api_key = self._api_key.text().strip()
        if not api_key:
            QMessageBox.warning(self, "Test Connection", "Enter an API key first.")
            return

        model_id = _MODELS[self._model.currentIndex()][1]
        try:
            import litellm

            litellm.completion(
                model=model_id,
                api_key=api_key,
                messages=[{"role": "user", "content": "Reply with OK."}],
                max_tokens=5,
                temperature=0,
            )
        except Exception as exc:
            QMessageBox.critical(self, "Test Connection", f"Connection failed:\n{str(exc)[:500]}")
            return

        QMessageBox.information(self, "Test Connection", "✓ Connected")

    def get_values(self) -> dict:
        return {
            "api_key":    self._api_key.text().strip(),
            "model":      _MODELS[self._model.currentIndex()][1],
            "browser":    _BROWSERS[self._browser.currentIndex()][1],
            "auto_run":   self._auto_run.isChecked(),
            "is_gemma":   _MODELS[self._model.currentIndex()][1] in _GEMMA_IDS,
        }

    @staticmethod
    def _field_label(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setStyleSheet("color: #a0a0a8; font-size: 12px; font-weight: 600;")
        return lbl

    @staticmethod
    def _divider() -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setStyleSheet("background-color: #26262b; border: none; max-height: 1px;")
        return line
