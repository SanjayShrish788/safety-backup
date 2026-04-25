"""Desktop Agent — Autonomous vision loop for desktop interactions using PyAutoGUI and Tesseract."""
import os
import json
import time
import base64
import io
from PIL import Image, ImageDraw
import pyautogui
import pytesseract
import litellm
import pygetwindow as gw

# Tesseract needs to be installed on system.
# Windows path typically: C:\\Program Files\\Tesseract-OCR\\tesseract.exe
# If it's in PATH, this usually just works. 
# You might need to set it explicitly if not in PATH:
# pytesseract.pytesseract.tesseract_cmd = r"C:\\Program Files\\Tesseract-OCR\\tesseract.exe"

SYSTEM_PROMPT = """You are AIDA's Desktop Computer Vision Agent.
You are given a user task and a screenshot of the user's primary monitor.
Current mouse cursor position is denoted by a RED transparent circle with a white border.
You MUST output ONLY valid JSON in the following format:
{
    "action": "click_text" | "click_coordinate" | "double_click" | "right_click" | "left_click_drag" | "type" | "hotkey" | "press" | "scroll" | "wait" | "complete",
    "text": "Text to click/type (for click_text, type, hotkey, press, right_click)",
    "x": 0, "y": 0,
    "amount": -500,
    "seconds": 2
}

Guidelines:
1. To click elements with text, use `click_text`. Provide exactly the text visible on the button/menu. The system will use OCR to find and click it exactly. (e.g. "File", "Settings", "Save")
2. To right-click, use `right_click`. You can pass "text" to right-click a word via OCR, or "x" and "y" for coordinates.
3. To drag, use `left_click_drag` providing the target "x" and "y". It will hold left click and drag to that location from the current position.
4. If the target is an icon with no text, use `click_coordinate` and estimate X/Y coordinates based on the screenshot. (Screen is usually top-left 0,0).
5. To open apps like Settings or Excel, you can press the hotkey "win", wait 1 second, type the app name, and press "enter".
6. To click something twice, use `double_click` with X/Y or combine it with `click_text` by first clicking the text to select it.
7. If the task is finished, return `{"action": "complete"}`.
"""

def _take_screenshot() -> tuple[Image.Image, str]:
    """Take screenshot, draw cursor overlay, and return PIL Image + base64 string."""
    img = pyautogui.screenshot()
    
    # Draw cursor overlay
    try:
        mx, my = pyautogui.position()
        draw = ImageDraw.Draw(img, 'RGBA')
        r = 12  # radius
        # Red circle with 40% transparency (alpha 102), white outline
        draw.ellipse((mx - r, my - r, mx + r, my + r), fill=(255, 0, 0, 102), outline=(255, 255, 255, 255), width=2)
    except Exception as e:
        print(f"[Desktop Agent] Failed to draw cursor: {e}")
        
    buffered = io.BytesIO()
    img.save(buffered, format="PNG")
    img_str = base64.b64encode(buffered.getvalue()).decode("utf-8")
    return img, img_str

def _get_window_context() -> str:
    """Get active foreground window and a list of visible background windows."""
    try:
        active = gw.getActiveWindow()
        active_title = active.title if active else "None"
        
        all_windows = [w.title for w in gw.getWindowsWithTitle('') if w.title and w.visible]
        # Keep unique, non-empty names
        unique_windows = list(set([w for w in all_windows if w.strip()]))
        
        # Limit to 10 to avoid token bloat
        if len(unique_windows) > 10:
            unique_windows = unique_windows[:10] + ["..."]
            
        return f"Currently Focused Window: '{active_title}'\nOther Visible Windows: {', '.join(unique_windows)}"
    except Exception as e:
        print(f"[Desktop Agent] Window context error: {e}")
        return "Window Context: Unavailable"

def _find_text_coordinates(image: Image.Image, text: str) -> tuple[int, int] | None:
    """Use Tesseract OCR to find the center coordinate of a given text."""
    try:
        data = pytesseract.image_to_data(image, output_type=pytesseract.Output.DICT)
    except Exception as e:
        print(f"[Desktop Agent] OCR error: {e}")
        return None

    target = text.lower().strip()
    target_words = target.split()

    if not target_words:
        return None

    n_words = len(data['text'])
    
    # Try finding multi-word sequence
    for i in range(n_words - len(target_words) + 1):
        match = True
        for j, t_word in enumerate(target_words):
            if t_word not in str(data['text'][i+j]).lower().strip():
                match = False
                break
        
        if match:
            # We found the sequence sequence! Let's get bounding box of the whole sequence
            left = data['left'][i]
            top = data['top'][i]
            right = data['left'][i + len(target_words) - 1] + data['width'][i + len(target_words) - 1]
            bottom = max(data['top'][i+j] + data['height'][i+j] for j in range(len(target_words)))
            
            center_x = left + (right - left) // 2
            center_y = top + (bottom - top) // 2
            return center_x, center_y

    # Fallback to single word substring matches
    for i in range(n_words):
        word = str(data['text'][i]).lower().strip()
        if target in word and len(word) > 0 and len(target) > 2:
            left, top, width, height = data['left'][i], data['top'][i], data['width'][i], data['height'][i]
            return left + width // 2, top + height // 2

    return None

def _execute_action(action_data: dict, img: Image.Image) -> str:
    """Execute the JSON action and return a status string."""
    action = action_data.get("action")
    
    if action == "click_text":
        text = action_data.get("text", "")
        print(f"[Desktop Agent] Scanning screen for text: '{text}' ...")
        coords = _find_text_coordinates(img, text)
        if coords:
            x, y = coords
            print(f"[Desktop Agent] Found '{text}' at ({x}, {y}). Clicking.")
            pyautogui.click(x, y)
            return f"Clicked text '{text}' at {x},{y}"
        else:
            print(f"[Desktop Agent] Could not find text '{text}' on screen.")
            return f"Error: Text '{text}' not found on screen."
            
    elif action == "click_coordinate":
        x = action_data.get("x", 0)
        y = action_data.get("y", 0)
        print(f"[Desktop Agent] Clicking coordinate ({x}, {y})")
        pyautogui.click(x, y)
        return f"Clicked coordinates {x},{y}"
        
    elif action == "double_click":
        x = action_data.get("x", 0)
        y = action_data.get("y", 0)
        print(f"[Desktop Agent] Double clicking ({x}, {y})")
        pyautogui.doubleClick(x, y)
        return f"Double clicked {x},{y}"
        
    elif action == "right_click":
        text = action_data.get("text", "")
        if text:
            print(f"[Desktop Agent] Scanning screen for text to right-click: '{text}' ...")
            coords = _find_text_coordinates(img, text)
            if coords:
                x, y = coords
                print(f"[Desktop Agent] Found '{text}' at ({x}, {y}). Right clicking.")
                pyautogui.rightClick(x, y)
                return f"Right-clicked text '{text}' at {x},{y}"
            else:
                return f"Error: Text '{text}' not found for right click."
        else:
            x, y = action_data.get("x", 0), action_data.get("y", 0)
            print(f"[Desktop Agent] Right-clicking ({x}, {y})")
            pyautogui.rightClick(x, y)
            return f"Right clicked {x},{y}"
            
    elif action == "left_click_drag":
        x = action_data.get("x", 0)
        y = action_data.get("y", 0)
        print(f"[Desktop Agent] Dragging to ({x}, {y})")
        pyautogui.dragTo(x, y, duration=0.8, button='left')
        return f"Dragged mouse to {x},{y}"
        
    elif action == "type":
        text = action_data.get("text", "")
        print(f"[Desktop Agent] Typing: '{text}'")
        pyautogui.typewrite(text, interval=0.02)
        return f"Typed '{text}'"
        
    elif action == "hotkey":
        text = action_data.get("text", "")
        keys = text.split("+")
        print(f"[Desktop Agent] Pressing hotkey: {keys}")
        pyautogui.hotkey(*[k.strip().lower() for k in keys])
        return f"Pressed hotkey {text}"
        
    elif action == "press":
        text = action_data.get("text", "")
        print(f"[Desktop Agent] Pressing key: {text}")
        pyautogui.press(text.lower())
        return f"Pressed key {text}"
        
    elif action == "scroll":
        amount = action_data.get("amount", -500)
        print(f"[Desktop Agent] Scrolling: {amount}")
        pyautogui.scroll(amount)
        return f"Scrolled by {amount}"
        
    elif action == "wait":
        seconds = action_data.get("seconds", 2)
        print(f"[Desktop Agent] Waiting {seconds}s...")
        time.sleep(seconds)
        return f"Waited {seconds} seconds"
        
    elif action == "complete":
        return "Task complete."
        
    return f"Unknown action: {action}"

def desktop_task(task_description: str) -> str:
    """
    Autonomously control the Windows desktop to complete the given task.
    Takes a screenshot, passes it to the LLM, parses the JSON action,
    executes it via PyAutoGUI, and loops until done.
    """
    model = os.getenv("AIDA_MODEL", "gpt-4o")
    if "mini" in model.lower():
        model = "gpt-4o" # Force larger model for complex desktop vision if possible, but respect env
    api_key = os.getenv("OPENAI_API_KEY")
    
    print(f"\n[Desktop Agent] Starting task: {task_description}")
    
    history = []
    consecutive_duplicates = 0
    last_action_str = ""
    
    for step in range(15):  # Max 15 steps to prevent infinite loop
        print(f"\n[Desktop Agent] --- Step {step+1} ---")
        img, img_b64 = _take_screenshot()
        win_context = _get_window_context()
        
        stuck_warning = ""
        if consecutive_duplicates >= 2:
            stuck_warning = f"\nWARNING: You are STUCK in a loop. You have repeated the exact same action '{last_action_str}' {consecutive_duplicates} times. Use a completely different strategy right now."
            
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": f"Task: {task_description}\n{win_context}\nHistory: {json.dumps(history)}{stuck_warning}\n\nLook at this screenshot and output the next JSON action. Only output JSON."},
            {
                "role": "user",
                "content": [
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/png;base64,{img_b64}",
                            "detail": "high"
                        }
                    }
                ]
            }
        ]
        
        try:
            response = litellm.completion(
                model=model,
                messages=messages,
                response_format={"type": "json_object"},
                api_key=api_key
            )
            content = response.choices[0].message.content
            action_data = json.loads(content)
        except Exception as e:
            print(f"[Desktop Agent] LLM Error: {e}")
            return f"Failed due to LLM error: {e}"
            
        print(f"[Desktop Agent] LLM Action: {json.dumps(action_data)}")
        
        # Track duplicate stalling
        current_action_str = json.dumps(action_data, sort_keys=True)
        if current_action_str == last_action_str and action_data.get("action") not in ("wait", "scroll"):
            consecutive_duplicates += 1
        else:
            consecutive_duplicates = 0
            last_action_str = current_action_str
        
        if action_data.get("action") == "complete":
            print("[Desktop Agent] Task completed successfully.")
            return "Task completed successfully."
            
        result = _execute_action(action_data, img)
        history.append({"action": action_data, "result": result})
        
        # Pause slightly between actions to let UI react
        time.sleep(1)
        
    print("[Desktop Agent] Reached max steps (15). Terminating.")
    return "Task stopped after 15 steps (max limit reached)."

if __name__ == "__main__":
    # Test script locally
    import dotenv
    dotenv.load_dotenv(override=True)
    desktop_task("Open notepad and type 'hello world'")
