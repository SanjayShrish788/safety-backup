"""
Atlas-style browser agent using Playwright.
Uses existing Edge profile so user is already 
logged into all sites.
"""

import os
import time
import base64
import json
import threading
import litellm
from pathlib import Path
from typing import Callable, Optional
from dotenv import load_dotenv

load_dotenv()

# Path to user's actual Edge profile
EDGE_PROFILE = str(
    Path(os.environ.get('USERPROFILE', '')) / 
    'AppData' / 'Local' / 'Microsoft' / 
    'Edge' / 'User Data'
)

_browser_context = None
_page = None
_playwright = None
_lock = threading.Lock()

def get_page():
    global _browser_context, _page, _playwright
    
    with _lock:
        if _page is not None:
            try:
                _ = _page.url
                return _page
            except:
                _page = None
                _browser_context = None
        
        from playwright.sync_api import sync_playwright
        
        _playwright = sync_playwright().start()
        
        # Use a COPY of edge profile (can't use 
        # original while Edge is running)
        session_dir = Path('aida/browser_sessions/edge_session')
        session_dir.mkdir(parents=True, exist_ok=True)
        
        try:
            # Try with msedge channel first
            _browser_context = _playwright.chromium\
                .launch_persistent_context(
                    user_data_dir=str(session_dir),
                    channel='msedge',
                    headless=False,
                    args=[
                        '--start-maximized',
                        '--no-sandbox',
                        '--disable-blink-features=AutomationControlled'
                    ],
                    viewport=None
                )
        except Exception as e:
            print(f"Edge failed ({e}), using Chromium")
            _browser_context = _playwright.chromium\
                .launch_persistent_context(
                    user_data_dir=str(session_dir),
                    headless=False,
                    args=['--start-maximized'],
                    viewport=None
                )
        
        if _browser_context.pages:
            _page = _browser_context.pages[0]
        else:
            _page = _browser_context.new_page()
        
        return _page


def take_screenshot() -> str:
    """Take screenshot, return base64."""
    page = get_page()
    img_bytes = page.screenshot(full_page=False)
    return base64.b64encode(img_bytes).decode()


def execute_action(page, action: dict) -> str:
    """Execute one action from GPT-4o."""
    a = action.get('action', '')
    
    if a == 'navigate':
        url = action.get('url', '')
        if not url.startswith('http'):
            url = 'https://' + url
        page.goto(url, wait_until='domcontentloaded',
                  timeout=15000)
        time.sleep(2)
        return f"Navigated to {url}"
    
    elif a == 'click':
        x, y = action.get('x', 0), action.get('y', 0)
        page.mouse.click(x, y)
        time.sleep(0.8)
        return f"Clicked ({x},{y})"
    
    elif a == 'type':
        text = action.get('text', '')
        page.keyboard.type(text, delay=30)
        time.sleep(0.3)
        return f"Typed: {text}"
    
    elif a == 'press':
        key = action.get('key', 'Enter')
        page.keyboard.press(key)
        time.sleep(0.5)
        return f"Pressed {key}"
    
    elif a == 'scroll':
        amount = action.get('amount', 500)
        page.mouse.wheel(0, amount)
        time.sleep(0.5)
        return f"Scrolled"
    
    elif a == 'wait':
        secs = action.get('seconds', 2)
        time.sleep(secs)
        return f"Waited {secs}s"
    
    elif a == 'extract':
        return action.get('data', '')
    
    elif a == 'complete':
        return action.get('result', 'Done')
    
    return f"Unknown: {a}"


def ask_vision(task, screenshot_b64, 
               history, step) -> dict:
    """Ask GPT-4o what to do next."""
    
    system = """You are an AI browser agent like Atlas.
Look at the browser screenshot and return the next 
action as a single JSON object.

Available actions:
{"action":"navigate","url":"https://...","description":"..."}
{"action":"click","x":450,"y":320,"description":"..."}
{"action":"type","text":"hello","description":"..."}
{"action":"press","key":"Enter","description":"..."}
{"action":"scroll","amount":500,"description":"..."}
{"action":"wait","seconds":2,"description":"..."}
{"action":"extract","data":"text you read","description":"..."}
{"action":"complete","result":"final answer","description":"..."}

Rules:
- Return ONLY the JSON object, nothing else
- Coordinates are pixels from top-left of screenshot
- Click the CENTER of buttons/links/inputs
- For text inputs: click first, then type
- When task is done: return complete action
- Read page content carefully before acting"""

    messages = [{"role":"system","content":system}]
    
    for h in history[-4:]:
        messages.append({
            "role":"assistant",
            "content":json.dumps(h['action'])
        })
        messages.append({
            "role":"user",
            "content":f"Result: {h['result']}"
        })
    
    messages.append({
        "role":"user",
        "content":[
            {
                "type":"text",
                "text":f"Task: {task}\nStep {step}. Return JSON only."
            },
            {
                "type":"image_url",
                "image_url":{
                    "url":f"data:image/png;base64,{screenshot_b64}",
                    "detail":"high"
                }
            }
        ]
    })
    
    model = os.getenv('VISION_MODEL', 'gpt-4o')
    response = litellm.completion(
        model=model,
        messages=messages,
        max_tokens=300,
        temperature=0.1
    )
    
    content = response.choices[0].message.content.strip()
    if '```' in content:
        parts = content.split('```')
        content = parts[1] if len(parts) > 1 else parts[0]
        if content.startswith('json'):
            content = content[4:]
    
    return json.loads(content.strip())


def browser_task(
    task: str,
    on_screenshot: Callable = None,
    on_action: Callable = None,
    max_steps: int = 20
) -> str:
    """
    Execute browser task Atlas-style.
    Vision loop: screenshot → GPT-4o → action → repeat
    """
    page = get_page()
    history = []
    extracted = []
    
    if on_action:
        on_action(f"Starting browser task: {task}")
    
    for step in range(1, max_steps + 1):
        # Take screenshot
        if on_action:
            on_action(f"Step {step}: Taking screenshot...")
        
        screenshot = take_screenshot()
        
        # Show in UI
        if on_screenshot and screenshot:
            try:
                import base64 as b64
                from PyQt6.QtGui import QPixmap
                from PyQt6.QtCore import QByteArray
                img_data = b64.b64decode(screenshot)
                pixmap = QPixmap()
                pixmap.loadFromData(QByteArray(img_data))
                if not pixmap.isNull():
                    on_screenshot(pixmap)
            except:
                pass
        
        # Ask GPT-4o
        if on_action:
            on_action(f"Step {step}: Analyzing screen...")
        
        try:
            action = ask_vision(
                task, screenshot, history, step
            )
        except json.JSONDecodeError:
            if on_action:
                on_action(f"Step {step}: Retrying...")
            continue
        except Exception as e:
            return f"Vision error: {e}"
        
        # Check if done
        if action.get('action') == 'complete':
            result = action.get('result', 'Done')
            if extracted:
                result = '\n'.join(extracted)
            return result
        
        # Execute
        if on_action:
            on_action(
                f"Step {step}: "
                f"{action.get('description', '...')}"
            )
        
        result = execute_action(page, action)
        
        if action.get('action') == 'extract':
            extracted.append(action.get('data', ''))
        
        history.append({
            'step': step,
            'action': action,
            'result': result
        })
    
    return '\n'.join(extracted) if extracted \
           else "Reached max steps"


def browser_close():
    global _browser_context, _page, _playwright
    with _lock:
        try:
            if _browser_context:
                _browser_context.close()
            if _playwright:
                _playwright.stop()
        except:
            pass
        _browser_context = None
        _page = None
        _playwright = None
    return "Browser closed"


def browser_is_connected() -> bool:
    return _page is not None


def create_email_summary_doc(sender, emails, 
                              summary) -> str:
    from aida.controller.docx_generator import \
        DocxGenerator
    return DocxGenerator().create_email_summary(
        sender, emails, summary
    )

def create_report_doc(title, content, 
                      filename=None) -> str:
    from aida.controller.docx_generator import \
        DocxGenerator
    return DocxGenerator().create_general_report(
        title, content, filename
    )

