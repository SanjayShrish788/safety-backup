"""
Browser agent for AIDA.
Uses Playwright DOM automation + LLM text extraction.

Connects to user's REAL Edge browser via CDP (keeps logins).
Uses DIRECT DOM manipulation instead of unreliable vision loop.
"""

import os
import sys
import time
import base64
import json
import subprocess
import concurrent.futures
import litellm
from pathlib import Path
from typing import Callable, Optional
from dotenv import load_dotenv

load_dotenv()

_browser = None
_context = None
_page = None
_playwright_inst = None

CDP_PORT = 9222

EDGE_PATH = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
if not Path(EDGE_PATH).exists():
    EDGE_PATH = r"C:\Program Files\Microsoft\Edge\Application\msedge.exe"

EDGE_USER_DATA = str(
    Path(os.environ.get('LOCALAPPDATA', '')) /
    'Microsoft' / 'Edge' / 'User Data'
)

# ── Thread setup ─────────────────────────────────────────

def _init_pw_thread():
    import asyncio
    if sys.platform == 'win32':
        asyncio.set_event_loop_policy(
            asyncio.WindowsProactorEventLoopPolicy()
        )
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

_pw_executor = concurrent.futures.ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="playwright",
    initializer=_init_pw_thread
)

def _submit(fn, *args, timeout=300, **kwargs):
    future = _pw_executor.submit(fn, *args, **kwargs)
    return future.result(timeout=timeout)


# ── Browser connection (PW thread only) ──────────────────

def _launch_edge_with_debug():
    """Kill Edge, relaunch with remote debugging port."""
    subprocess.run(
        ['taskkill', '/f', '/im', 'msedge.exe'],
        capture_output=True
    )
    time.sleep(2)
    subprocess.Popen([
        EDGE_PATH,
        f'--remote-debugging-port={CDP_PORT}',
        '--restore-last-session',
        f'--user-data-dir={EDGE_USER_DATA}',
    ])
    time.sleep(3)
    print(f"[browser] Edge relaunched with debug port {CDP_PORT}")


def _ensure_connected():
    """Ensure we have a live CDP connection to Edge."""
    global _browser, _context, _playwright_inst

    # Already connected?
    if _browser is not None and _context is not None:
        try:
            # Test the connection is alive
            _ = _context.pages
            return
        except Exception:
            # Connection died, reconnect
            _browser = None
            _context = None
            try:
                if _playwright_inst:
                    _playwright_inst.stop()
            except Exception:
                pass
            _playwright_inst = None

    from playwright.sync_api import sync_playwright

    _playwright_inst = sync_playwright().start()

    connected = False
    for attempt in range(2):
        try:
            _browser = _playwright_inst.chromium.connect_over_cdp(
                f'http://localhost:{CDP_PORT}',
                timeout=5000
            )
            connected = True
            break
        except Exception:
            if attempt == 0:
                print("[browser] Relaunching Edge with debug port...")
                _launch_edge_with_debug()

    if not connected:
        raise RuntimeError("Could not connect to Edge")

    if _browser.contexts:
        _context = _browser.contexts[0]
    else:
        _context = _browser.new_context()

    print("[browser] Connected to Edge")


def _new_tab():
    """Open a fresh tab. Returns the page."""
    global _page
    _ensure_connected()
    _page = _context.new_page()
    return _page


def _close_tab():
    """Close the current AIDA tab (not the browser)."""
    global _page
    if _page:
        try:
            _page.close()
        except Exception:
            pass
        _page = None


def _ensure_page():
    global _page
    if _page is not None:
        try:
            _ = _page.url
            return _page
        except Exception:
            _page = None
    return _new_tab()


def _take_screenshot():
    page = _ensure_page()
    img = page.screenshot(full_page=False)
    return base64.b64encode(img).decode()

def _inject_badge(page):
    try:
        inject_script = """
        if (!document.getElementById('aida-overlay')) {
            const div = document.createElement('div');
            div.id = 'aida-overlay';
            div.style.position = 'fixed';
            div.style.top = '0';
            div.style.left = '0';
            div.style.width = '100vw';
            div.style.height = '100vh';
            div.style.pointerEvents = 'none';
            div.style.border = '5px solid #7c3aed';
            div.style.boxShadow = 'inset 0 0 20px rgba(124, 58, 237, 0.5)';
            div.style.zIndex = '99999999';
            div.style.boxSizing = 'border-box';
            
            const badge = document.createElement('div');
            badge.innerText = '🤖 AIDA Automating...';
            badge.style.position = 'absolute';
            badge.style.top = '10px';
            badge.style.right = '20px';
            badge.style.backgroundColor = '#7c3aed';
            badge.style.color = '#fff';
            badge.style.padding = '8px 16px';
            badge.style.borderRadius = '20px';
            badge.style.fontFamily = 'monospace';
            badge.style.fontWeight = 'bold';
            badge.style.boxShadow = '0 4px 6px rgba(0,0,0,0.3)';
            
            div.appendChild(badge);
            document.body.appendChild(div);
        }
        """
        page.evaluate(inject_script)
    except Exception:
        pass


# ── DOM-based actions (fast, reliable) ───────────────────

def _navigate(url: str) -> str:
    """Navigate to URL."""
    page = _ensure_page()
    if not url.startswith('http'):
        url = 'https://' + url
    page.goto(url, wait_until='domcontentloaded', timeout=20000)
    _inject_badge(page)
    time.sleep(2)
    # Dismiss cookie/consent dialogs
    for sel in [
        'button:has-text("Accept all")',
        'button:has-text("Accept")',
        'button:has-text("I agree")',
        'button:has-text("Agree")',
        '[aria-label="Accept all"]',
    ]:
        try:
            btn = page.locator(sel).first
            if btn.is_visible(timeout=500):
                btn.click()
                time.sleep(1)
                break
        except Exception:
            continue
    return f"Navigated to {page.url}"


def _search(query: str) -> str:
    """Find search box on current page and search."""
    page = _ensure_page()
    search_selectors = [
        'input[name="search_query"]',      # YouTube
        'input[name="q"]',                 # Google
        'textarea[name="q"]',              # Google new
        'input[data-testid="search-input"]',  # GitHub
        'input.header-search-input',       # GitHub old
        'input[type="search"]',
        'input[role="searchbox"]',
        'input[role="combobox"]',
        'input[aria-label*="earch"]',
        'input[aria-label*="Search"]',
        'input[placeholder*="earch"]',
        'input[placeholder*="Search"]',
        'input[title*="earch"]',
    ]
    for sel in search_selectors:
        try:
            el = page.locator(sel).first
            if el.is_visible(timeout=1000):
                el.click()
                time.sleep(0.3)
                el.fill(query)
                time.sleep(0.3)
                el.press('Enter')
                time.sleep(3)
                _inject_badge(page)
                return f"Searched for '{query}' on {page.url}"
        except Exception:
            continue

    # Fallback: use slash key (GitHub shortcut) then type
    try:
        page.keyboard.press('/')
        time.sleep(0.5)
        page.keyboard.type(query, delay=50)
        time.sleep(0.3)
        page.keyboard.press('Enter')
        time.sleep(3)
        _inject_badge(page)
        return f"Searched for '{query}' on {page.url}"
    except Exception:
        pass

    # Last resort: keyboard
    page.keyboard.type(query, delay=50)
    page.keyboard.press('Enter')
    time.sleep(3)
    return f"Typed and searched for '{query}'"


def _read_page() -> str:
    """Read visible text from current page."""
    page = _ensure_page()
    text = page.inner_text('body')
    return text[:8000]


def _get_links() -> str:
    """Get all links from current page."""
    page = _ensure_page()
    links = page.eval_on_selector_all(
        'a[href]',
        """els => els.slice(0, 30).map(el => ({
            text: el.innerText.trim().substring(0, 100),
            href: el.href
        })).filter(l => l.text.length > 0)"""
    )
    return json.dumps(links, indent=2)


# ── LLM helpers (no Playwright needed) ───────────────────

def _plan_task(task: str) -> dict:
    """Use LLM to plan: what URL + search query for this task?"""
    model = os.getenv('AIDA_MODEL', 'gpt-4o-mini')
    api_key = os.getenv('OPENAI_API_KEY', '')

    response = litellm.completion(
        model=model,
        api_key=api_key,
        messages=[
            {"role": "system", "content": """You plan browser automation steps.
Given a task, return a JSON object with:
- "url": the URL to navigate to (or null if already there)
- "search_query": what to search for on the page (or null)
- "extract_instruction": what data to extract from the page

Return ONLY valid JSON, nothing else.

Examples:
Task: "Open Google"
{"url": "https://www.google.com", "search_query": null, "extract_instruction": null}

Task: "Search Google for AI agents"
{"url": "https://www.google.com", "search_query": "AI agents", "extract_instruction": "top 5 search result titles and URLs"}

Task: "Go to YouTube and find Python tutorials"
{"url": "https://www.youtube.com", "search_query": "Python tutorials", "extract_instruction": "top 3 video titles, channel names, and URLs"}

Task: "Open Gmail and check my emails"
{"url": "https://mail.google.com", "search_query": null, "extract_instruction": "latest 5 email subjects and senders"}"""},
            {"role": "user", "content": f"Task: {task}"}
        ],
        max_tokens=200,
        temperature=0
    )

    content = response.choices[0].message.content.strip()
    if '```' in content:
        content = content.split('```')[1]
        if content.startswith('json'):
            content = content[4:]
        content = content.strip()
    if not content.startswith('{'):
        start = content.find('{')
        end = content.rfind('}')
        if start != -1 and end != -1:
            content = content[start:end+1]

    return json.loads(content)


def _extract_answer(task: str, page_text: str, links_json: str = "") -> str:
    """Use LLM to extract the answer from page text."""
    model = os.getenv('AIDA_MODEL', 'gpt-4o-mini')
    api_key = os.getenv('OPENAI_API_KEY', '')

    prompt = f"""Based on the following web page content, answer the user's task.

TASK: {task}

PAGE CONTENT:
{page_text[:6000]}
"""
    if links_json:
        prompt += f"\nLINKS ON PAGE:\n{links_json[:2000]}\n"

    prompt += "\nProvide a clear, concise answer based on the page content above."

    response = litellm.completion(
        model=model,
        api_key=api_key,
        messages=[
            {"role": "system", "content":
             "You extract information from web page text. "
             "Give concise, factual answers based only on the content provided. "
             "Format results nicely with numbered lists when appropriate."},
            {"role": "user", "content": prompt}
        ],
        max_tokens=500,
        temperature=0
    )

    return response.choices[0].message.content.strip()


# ── Core task execution (PW thread) ─────────────────────

def _browser_task_impl(task: str, max_steps: int = 25) -> str:
    """
    Execute a browser task using DOM automation + LLM.
    Runs entirely in the dedicated PW thread.

    Opens a new tab for the task and KEEPS IT OPEN so the
    user can see the results in their browser.
    """

    # Reuse the current tab if possible instead of infinitely spawning
    try:
        page = _ensure_page()
        print("[browser] Attached to active tab")
    except Exception as e:
        return f"Browser failed to connect: {e}"

    # Step 1: Plan
    print("[browser] Planning task...")
    try:
        plan = _plan_task(task)
        print(f"[browser] Plan: {json.dumps(plan)}")
    except Exception as e:
        return f"Planning failed: {e}"

    # Step 2: Navigate
    if plan.get('url'):
        print(f"[browser] Navigating to {plan['url']}...")
        try:
            result = _navigate(plan['url'])
            print(f"[browser] {result}")
        except Exception as e:
            print(f"[browser] Navigation error: {e}")
            return f"Could not navigate to {plan['url']}: {e}"

    # Step 3: Search
    if plan.get('search_query'):
        print(f"[browser] Searching for '{plan['search_query']}'...")
        try:
            result = _search(plan['search_query'])
            print(f"[browser] {result}")
        except Exception as e:
            print(f"[browser] Search error: {e}")

    # Step 4: Read page content
    print("[browser] Reading page content...")
    try:
        page_text = _read_page()
        links = _get_links()
        print(f"[browser] Got {len(page_text)} chars of text")
    except Exception as e:
        return f"Could not read page: {e}"

    # Step 5: Extract answer (if asked to find specific info)
    if plan.get('extract_instruction'):
        print("[browser] Extracting answer...")
        try:
            answer = _extract_answer(task, page_text, links)
            print("[browser] Done! Tab is open in your browser.")
            return answer
        except Exception as e:
            return f"Extraction failed: {e}"
    else:
        # Just navigation/search — tab stays open
        url = page.url
        print("[browser] Done! Tab is open in your browser.")
        return f"Done! The page is open in your browser: {url}"


def _close_browser():
    """Disconnect from browser (keeps Edge open)."""
    global _browser, _context, _page, _playwright_inst
    try:
        if _browser:
            _browser.close()
        if _playwright_inst:
            _playwright_inst.stop()
    except Exception:
        pass
    _browser = None
    _context = None
    _page = None
    _playwright_inst = None
    return "Browser disconnected"

def _send_whatsapp_message_internal(contact: str, message: str) -> str:
    """Send whatsapp message safely in playwright thread."""
    _ensure_page()
    if "whatsapp.com" not in _page.url:
        _page.goto("https://web.whatsapp.com/")
    _inject_badge(_page)
    
    # Wait for the DOM
    _page.wait_for_selector('div[contenteditable="true"]', timeout=30000)
    
    # Search contact
    search_box = _page.locator('div[contenteditable="true"][data-tab="3"]')
    if search_box.count() == 0:
        search_box = _page.locator('div[contenteditable="true"]').first
    
    search_box.fill(contact)
    _page.keyboard.press("Enter")
    
    # Wait for chat box to appear
    _page.wait_for_timeout(2000)
    
    # Text box for message
    # It usually has data-tab="10" or aria-placeholder="Type a message"
    message_box = _page.locator('div[contenteditable="true"][data-tab="10"]')
    if message_box.count() == 0:
        message_box = _page.locator('div[contenteditable="true"]').last
        
    message_box.fill(message)
    _page.keyboard.press("Enter")
    
    return f"Successfully sent WhatsApp message to {contact}"


# ── Public API (safe from asyncio / IPython) ─────────────

def get_page():
    """Get browser page, launching if needed."""
    return _submit(_ensure_page)

def take_screenshot() -> str:
    """Take screenshot, return base64 PNG."""
    return _submit(_take_screenshot)

def execute_action(page_unused, action: dict) -> str:
    """Execute one browser action."""
    return _submit(_execute_action_simple, action)

def _execute_action_simple(action):
    a = action.get('action', '')
    if a == 'navigate':
        return _navigate(action.get('url', ''))
    elif a == 'search':
        return _search(action.get('query', ''))
    elif a == 'read_page':
        return _read_page()
    else:
        return f"Unknown action: {a}"

def browser_close():
    """Disconnect from the browser."""
    return _submit(_close_browser, timeout=15)

def browser_is_connected() -> bool:
    return _page is not None

def send_whatsapp_message(contact: str, message: str) -> str:
    """Hardware accelerated whatsapp sender."""
    return _submit(_send_whatsapp_message_internal, contact, message)

def browser_task(
    task: str,
    on_screenshot: Callable = None,
    on_action: Callable = None,
    max_steps: int = 25
) -> str:
    """
    Execute any browser task using DOM automation.

    Connects to user's real Edge browser (all logins intact).
    Safe to call from asyncio / IPython kernel.

    Examples:
        browser_task("Go to google.com")
        browser_task("Search Google for AI desktop agents")
        browser_task("Go to YouTube find Python tutorials")
        browser_task("Open Gmail and check emails")
    """
    return _submit(
        _browser_task_impl, task, max_steps,
        timeout=120
    )


def create_email_summary_doc(sender, emails, summary):
    from aida.controller.docx_generator import DocxGenerator
    return DocxGenerator().create_email_summary(sender, emails, summary)

def create_report_doc(title, content, filename=None):
    from aida.controller.docx_generator import DocxGenerator
    return DocxGenerator().create_general_report(title, content, filename)
