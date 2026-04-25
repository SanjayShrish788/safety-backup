"""Vision-driven browser agent using screenshots and the AIDA extension bridge."""
from __future__ import annotations

import json
import os
import threading
import time
from typing import Optional

from openai import OpenAI
from PyQt6.QtCore import QObject, pyqtSignal


class VisionBrowserAgent(QObject):
    screenshot_taken = pyqtSignal(str)
    action_taken = pyqtSignal(str)
    message_update = pyqtSignal(str)
    task_complete = pyqtSignal(str)
    error_occurred = pyqtSignal(str)

    def __init__(self):
        super().__init__()
        self._client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
        self._server = None
        self._running = False
        self._thread = None
        self.max_steps = 15

    def _get_server(self):
        if self._server is None:
            from aida.controller.vision_browser import get_server

            self._server = get_server()
        return self._server

    def is_browser_connected(self) -> bool:
        try:
            return self._get_server().is_connected()
        except Exception:
            return False

    def run_task(self, task: str):
        if self._running:
            self.error_occurred.emit("Another browser task is running.")
            return

        self._thread = threading.Thread(
            target=self._execute_task,
            args=(task,),
            daemon=True,
        )
        self._thread.start()

    def run_task_sync(self, task: str) -> str:
        if self._running:
            return "Another browser task is running."
        return self._run_task(task, emit_signals=False)

    def stop(self):
        self._running = False

    def _take_screenshot(self) -> Optional[str]:
        server = self._get_server()
        if not server.is_connected():
            raise Exception(
                "BROWSER_NOT_CONNECTED:\n"
                "The AIDA Bridge extension is not connected.\n"
                "Please:\n"
                "1. Open Edge browser\n"
                "2. Go to edge://extensions/\n"
                "3. Make sure AIDA Bridge shows green ON badge\n"
                "4. Try your command again"
            )

        result = server.execute("screenshot", timeout=10)
        screenshot_b64 = result.get("screenshot", "")
        if screenshot_b64:
            self.screenshot_taken.emit(screenshot_b64)
        return screenshot_b64

    def _ask_vision_model(
        self,
        task: str,
        screenshot_b64: str,
        history: list[str],
        url: str = "",
    ) -> dict:
        system_prompt = """You are an AI browser agent like Atlas or Comet. You control a web browser by looking at screenshots and deciding what to do next.

You will receive:
1. The user's task
2. A screenshot of the current browser state
3. History of actions taken so far

You must respond with a JSON object (no markdown, just raw JSON) with exactly this format:

For clicking:
{"action": "click", "x": 450, "y": 320, "description": "Clicking the search button"}

For typing:
{"action": "type", "x": 450, "y": 200, "text": "hello world", "description": "Typing search query"}

For pressing a key:
{"action": "key", "key": "Enter", "description": "Pressing Enter to search"}

For scrolling:
{"action": "scroll", "delta": 500, "description": "Scrolling down to see more"}

For navigating to URL:
{"action": "navigate", "url": "https://gmail.com", "description": "Going to Gmail"}

For opening new tab:
{"action": "new_tab", "url": "https://google.com", "description": "Opening Google in new tab"}

When task is complete:
{"action": "done", "result": "Full description of what was accomplished"}

When task cannot be completed:
{"action": "error", "message": "Explanation of why task failed"}

Rules:
- Look at the screenshot carefully
- Identify the most logical next action
- Use EXACT pixel coordinates from the screenshot
- For text fields, click them first then type
- After typing in search boxes, press Enter
- Wait for pages to load between actions
- If you see a login page, report it
- Maximum 15 steps per task
- Be precise with coordinates
- The screenshot is 1280x720 or similar resolution"""

        messages = [{"role": "system", "content": system_prompt}]
        if history:
            history_text = "Actions taken so far:\n"
            for item in history[-5:]:
                history_text += f"- {item}\n"
            messages.append({"role": "user", "content": history_text})
            messages.append({"role": "assistant", "content": "Understood, continuing task."})

        messages.append(
            {
                "role": "user",
                "content": [
                    {
                        "type": "text",
                        "text": (
                            f"Task: {task}\n"
                            f"Current URL: {url}\n"
                            "What should I do next? Respond with JSON only."
                        ),
                    },
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{screenshot_b64}",
                            "detail": "high",
                        },
                    },
                ],
            }
        )

        try:
            response = self._client.chat.completions.create(
                model="gpt-4o-mini",
                messages=messages,
                max_tokens=300,
                temperature=0.1,
            )
            content = response.choices[0].message.content.strip()
            if "```" in content:
                content = content.split("```")[1]
                if content.startswith("json"):
                    content = content[4:]
            return json.loads(content)
        except json.JSONDecodeError as exc:
            return {"action": "error", "message": f"Model response parse error: {exc}"}
        except Exception as exc:
            return {"action": "error", "message": f"Vision API error: {exc}"}

    def _execute_action(self, action: dict, emit_signals: bool = True) -> tuple[bool, str | None]:
        server = self._get_server()
        action_type = action.get("action")
        desc = action.get("description", action_type)
        if emit_signals:
            self.action_taken.emit(f"→ {desc}")

        try:
            if action_type == "click":
                server.execute("click", {"x": action["x"], "y": action["y"]})
                time.sleep(1)
            elif action_type == "type":
                server.execute("click", {"x": action["x"], "y": action["y"]})
                time.sleep(0.5)
                server.execute(
                    "type",
                    {"x": action["x"], "y": action["y"], "text": action["text"]},
                )
                time.sleep(0.5)
            elif action_type == "key":
                server.execute("key", {"key": action["key"]})
                time.sleep(1)
            elif action_type == "scroll":
                server.execute("scroll", {"delta": action.get("delta", 500)})
                time.sleep(0.5)
            elif action_type == "navigate":
                server.execute("navigate", {"url": action["url"]})
                time.sleep(2.5)
            elif action_type == "new_tab":
                server.execute("new_tab", {"url": action.get("url", "about:blank")})
                time.sleep(2)
            elif action_type == "done":
                result = action.get("result", "Task completed")
                if emit_signals:
                    self.task_complete.emit(result)
                return False, result
            elif action_type == "error":
                message = action.get("message", "Unknown error")
                if emit_signals:
                    self.error_occurred.emit(message)
                return False, message
            return True, None
        except Exception as exc:
            message = f"Action failed: {str(exc)[:100]}"
            if emit_signals:
                self.error_occurred.emit(message)
            return False, message

    def _execute_task(self, task: str):
        self._run_task(task, emit_signals=True)

    def _run_task(self, task: str, emit_signals: bool) -> str:
        self._running = True
        history: list[str] = []
        step = 0
        final_result = "Browser task stopped."
        if emit_signals:
            self.message_update.emit(f"Starting browser task: {task}")

        if not self.is_browser_connected():
            final_result = (
                "BROWSER_NOT_CONNECTED:\n"
                "The AIDA Bridge extension is not connected.\n"
                "Please:\n"
                "1. Open Edge browser\n"
                "2. Go to edge://extensions/\n"
                "3. Make sure AIDA Bridge shows green ON badge\n"
                "4. Try your command again"
            )
            if emit_signals:
                self.error_occurred.emit(final_result)
            self._running = False
            return final_result

        while self._running and step < self.max_steps:
            step += 1
            if emit_signals:
                self.action_taken.emit(f"Step {step}/{self.max_steps}")

            try:
                screenshot = self._take_screenshot()
            except Exception as exc:
                final_result = str(exc)
                if emit_signals:
                    self.error_occurred.emit(final_result)
                break

            if not screenshot:
                final_result = "Failed to take screenshot"
                if emit_signals:
                    self.error_occurred.emit(final_result)
                break

            try:
                current_url = self._get_server().execute("get_url", timeout=3).get("url", "")
            except Exception:
                current_url = ""

            if emit_signals:
                self.action_taken.emit("● Analyzing screenshot...")
            action = self._ask_vision_model(task, screenshot, history, current_url)
            desc = action.get("description", action.get("action", ""))
            history.append(desc)

            should_continue, action_result = self._execute_action(action, emit_signals=emit_signals)
            if action_result:
                final_result = action_result
            if not should_continue:
                break

            time.sleep(0.5)

        if step >= self.max_steps and self._running:
            final_result = f"Reached maximum steps ({self.max_steps}). Task may be incomplete."
            if emit_signals:
                self.task_complete.emit(final_result)

        self._running = False
        return final_result
