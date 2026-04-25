"""
Atlas-style vision browser agent for AIDA.
Uses Playwright + GPT-4o vision loop.
No extensions needed.
"""

import os
import sys
import time
import base64
import json
import threading
import litellm
from pathlib import Path
from typing import Callable, Optional
from dotenv import load_dotenv

load_dotenv()

_context = None
_page = None
_playwright_inst = None
_lock = threading.Lock()

# Use the browser type that worked in Step 2
# Set to 'msedge' if Edge worked, 'chromium' if not
BROWSER_TYPE = 'msedge'  # change to 'chromium' if needed

SESSION_DIR = Path('aida/browser_sessions/main')


def _launch_browser():
    """Launch browser. Called once, reused."""
    global _context, _page, _playwright_inst

    from playwright.sync_api import sync_playwright

    SESSION_DIR.mkdir(parents=True, exist_ok=True)
    _playwright_inst = sync_playwright().start()

    try:
        if BROWSER_TYPE == 'msedge':
            _context = _playwright_inst.chromium\
                .launch_persistent_context(
                    user_data_dir=str(SESSION_DIR),
                    channel='msedge',
                    headless=False,
                    args=['--start-maximized',
                          '--no-sandbox'],
                    viewport=None
                )
        else:
            _context = _playwright_inst.chromium\
                .launch_persistent_context(
                    user_data_dir=str(SESSION_DIR),
                    headless=False,
                    args=['--start-maximized'],
                    viewport=None
                )
    except Exception as e:
        # Fallback to chromium
        print(f"Primary browser failed ({e}), "
              f"using Chromium")
        _context = _playwright_inst.chromium\
            .launch_persistent_context(
                user_data_dir=str(SESSION_DIR),
                headless=False,
                args=['--start-maximized'],
                viewport=None
            )

    _page = _context.pages[0] \
            if _context.pages \
            else _context.new_page()

    print(f"Browser ready: {_page.url}")
    return _page


def get_page():
    """Get browser page, launching if needed."""
    global _page

    with _lock:
        if _page is not None:
            try:
                _ = _page.url
                return _page
            except Exception:
                _page = None

        return _launch_browser()


def take_screenshot() -> str:
    """Take screenshot, return base64 PNG."""
    page = get_page()
    img = page.screenshot(full_page=False)
    return base64.b64encode(img).decode()


def execute_action(page, action: dict) -> str:
    """Execute one vision agent action."""
    a = action.get('action', '')
    desc = action.get('description', a)

    try:
        if a == 'navigate':
            url = action.get('url', '')
            if not url.startswith('http'):
                url = 'https://' + url
            page.goto(
                url,
                wait_until='domcontentloaded',
                timeout=20000
            )
            time.sleep(2)
            return f"Navigated to {url}"

        elif a == 'click':
            x = action.get('x', 0)
            y = action.get('y', 0)
            page.mouse.click(x, y)
            time.sleep(1)
            return f"Clicked ({x},{y})"

        elif a == 'type':
            text = action.get('text', '')
            page.keyboard.type(text, delay=50)
            time.sleep(0.5)
            return f"Typed: {text}"

        elif a == 'press':
            key = action.get('key', 'Enter')
            page.keyboard.press(key)
            time.sleep(0.8)
            return f"Pressed {key}"

        elif a == 'scroll':
            amount = action.get('amount', 500)
            page.mouse.wheel(0, amount)
            time.sleep(0.8)
            return f"Scrolled {amount}px"

        elif a == 'wait':
            secs = action.get('seconds', 2)
            time.sleep(secs)
            return f"Waited {secs}s"

        elif a == 'extract':
            return action.get('data', '')

        elif a == 'complete':
            return action.get('result', 'Done')

        elif a == 'read_page':
            text = page.inner_text('body')
            return text[:3000]

        else:
            return f"Unknown action: {a}"

    except Exception as e:
        return f"Action failed: {str(e)[:100]}"


def ask_gpt4o_vision(
    task: str,
    screenshot_b64: str,
    history: list,
    step: int
) -> dict:
    """Ask GPT-4o vision what to do next."""

    system = """You are an AI browser agent like Atlas or Comet.
You see browser screenshots and control the browser.

Return ONLY a JSON object for the next action.
No markdown, no explanation, just JSON.

Available actions:
{"action":"navigate","url":"https://example.com","description":"Going to example.com"}
{"action":"click","x":640,"y":360,"description":"Clicking search button"}
{"action":"type","text":"hello world","description":"Typing search query"}
{"action":"press","key":"Enter","description":"Pressing Enter to search"}
{"action":"scroll","amount":500,"description":"Scrolling down to see more"}
{"action":"wait","seconds":2,"description":"Waiting for page to load"}
{"action":"read_page","description":"Reading page content"}
{"action":"extract","data":"the text I read from page","description":"Extracting email content"}
{"action":"complete","result":"final summary or answer","description":"Task complete"}

Important rules:
1. ONLY return JSON, absolutely nothing else
2. x,y are pixel coordinates from top-left
3. Click the CENTER of elements
4. After clicking an input field, then type into it
5. After typing in a search box, press Enter
6. When you have all needed info, return complete
7. For Gmail: navigate there first, wait for load
8. Be patient - wait after navigation
9. Read page content before extracting data
10. Coordinates must match what you see in screenshot"""

    messages = [{"role": "system", "content": system}]

    # Add conversation history for context
    for h in history[-6:]:
        messages.append({
            "role": "assistant",
            "content": json.dumps(h['action'])
        })
        messages.append({
            "role": "user",
            "content": f"Result of action: {h['result']}"
        })

    # Current screenshot with task
    messages.append({
        "role": "user",
        "content": [
            {
                "type": "text",
                "text": (
                    f"Task: {task}\n"
                    f"Step {step} of 25.\n"
                    f"Current URL: {get_page().url}\n"
                    f"What is the next action? "
                    f"Return ONLY JSON."
                )
            },
            {
                "type": "image_url",
                "image_url": {
                    "url": f"data:image/png;base64,{screenshot_b64}",
                    "detail": "high"
                }
            }
        ]
    })

    model = os.getenv('VISION_MODEL', 'gpt-4o')

    response = litellm.completion(
        model=model,
        messages=messages,
        max_tokens=400,
        temperature=0.1
    )

    content = response.choices[0].message.content
    content = content.strip()

    # Strip markdown if present
    if '```' in content:
        parts = content.split('```')
        for part in parts:
            part = part.strip()
            if part.startswith('json'):
                part = part[4:].strip()
            if part.startswith('{'):
                content = part
                break

    content = content.strip()

    # Validate it's JSON
    if not content.startswith('{'):
        # Try to find JSON in the response
        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            content = content[start:end+1]

    return json.loads(content)


def browser_task(
    task: str,
    on_screenshot: Callable = None,
    on_action: Callable = None,
    max_steps: int = 25
) -> str:
    """
    Execute any browser task Atlas-style.

    Examples:
        browser_task("Go to google.com and search for AI")
        browser_task("Open Gmail and read last 5 emails")
        browser_task("Go to YouTube find Python tutorials")
    """

    try:
        page = get_page()
    except Exception as e:
        return f"Browser failed to open: {e}"

    history = []
    extracted_data = []

    if on_action:
        on_action(f"Browser task: {task}")

    for step in range(1, max_steps + 1):
        # Take screenshot
        if on_action:
            on_action(
                f"Step {step}: Capturing browser..."
            )

        try:
            screenshot = take_screenshot()
        except Exception as e:
            return f"Screenshot failed: {e}"

        # Show screenshot in AIDA Live Screen panel
        if on_screenshot and screenshot:
            try:
                from PyQt6.QtGui import QPixmap
                from PyQt6.QtCore import QByteArray
                img_data = base64.b64decode(screenshot)
                pixmap = QPixmap()
                pixmap.loadFromData(QByteArray(img_data))
                if not pixmap.isNull():
                    on_screenshot(pixmap)
            except Exception:
                pass

        # Ask GPT-4o what to do
        if on_action:
            on_action(
                f"Step {step}: Analyzing with GPT-4o..."
            )

        try:
            action = ask_gpt4o_vision(
                task, screenshot, history, step
            )
        except json.JSONDecodeError as e:
            if on_action:
                on_action(
                    f"Step {step}: JSON parse error, retrying..."
                )
            continue
        except Exception as e:
            if on_action:
                on_action(f"Step {step}: Error: {e}")
            if step > 3:
                return f"Vision error: {e}"
            continue

        # Done?
        if action.get('action') == 'complete':
            result = action.get('result', '')
            if extracted_data:
                result = '\n\n'.join(extracted_data)
            if on_action:
                on_action("Task complete!")
            return result or "Task completed successfully"

        # Log the action
        if on_action:
            on_action(
                f"Step {step}: "
                f"{action.get('description', '...')}"
            )

        # Execute the action
        result = execute_action(page, action)

        # Collect extracted data
        if action.get('action') == 'extract':
            data = action.get('data', '')
            if data:
                extracted_data.append(data)

        history.append({
            'step': step,
            'action': action,
            'result': result
        })

    # Return whatever we extracted
    if extracted_data:
        return '\n\n'.join(extracted_data)
    return "Reached maximum steps without completing"


def browser_close():
    """Close the browser."""
    global _context, _page, _playwright_inst
    with _lock:
        try:
            if _context:
                _context.close()
            if _playwright_inst:
                _playwright_inst.stop()
        except Exception:
            pass
        _context = None
        _page = None
        _playwright_inst = None
    return "Browser closed"


def browser_is_connected() -> bool:
    """Check if browser is open."""
    return _page is not None


def create_email_summary_doc(
    sender: str,
    emails: list,
    summary: str
) -> str:
    from aida.controller.docx_generator import DocxGenerator
    return DocxGenerator().create_email_summary(
        sender, emails, summary
    )


def create_report_doc(
    title: str,
    content: str,
    filename: str = None
) -> str:
    from aida.controller.docx_generator import DocxGenerator
    return DocxGenerator().create_general_report(
        title, content, filename
    )
