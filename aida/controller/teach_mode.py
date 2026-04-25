"""Teach mode workflow recording and persistence."""
from __future__ import annotations

from datetime import datetime
import json
import pathlib
import re


WORKFLOWS_DIR = pathlib.Path(__file__).resolve().parents[1] / "workflows"


class TeachModeRecorder:
    def __init__(self):
        self.enabled = False
        self.steps: list[dict] = []

    def set_enabled(self, enabled: bool):
        self.enabled = enabled
        if enabled:
            self.steps = []

    def record(self, step_type: str, content: str):
        if not self.enabled:
            return
        self.steps.append(
            {
                "type": step_type,
                "content": content,
                "timestamp": datetime.now().isoformat(timespec="seconds"),
            }
        )

    def save(self, name: str) -> pathlib.Path:
        WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
        workflow = {"name": name, "steps": self.steps}
        path = WORKFLOWS_DIR / f"{_slugify(name)}.json"
        path.write_text(json.dumps(workflow, indent=2), encoding="utf-8")
        return path


def list_workflows() -> list[pathlib.Path]:
    WORKFLOWS_DIR.mkdir(parents=True, exist_ok=True)
    return sorted(WORKFLOWS_DIR.glob("*.json"), key=lambda p: p.stem.lower())


def load_workflow(path: pathlib.Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def delete_workflow(path: pathlib.Path):
    path.unlink(missing_ok=True)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "_", name.strip()).strip("_").lower()
    return slug or "workflow"
