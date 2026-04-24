# AIDA — AI-Powered Intelligent Desktop Agent

## Project Overview

AIDA is a desktop AI agent application for Windows 11 that can understand natural-language commands and autonomously operate the computer — clicking, typing, taking screenshots, executing code, and completing multi-step workflows. Think "Claude Computer Use" style, but as a local desktop application.

This is a final-year major project. Review 2 demo is on **April 27, 2026**. Code must be working and demoable by then.

## Foundation

The execution engine (screenshot capture, mouse/keyboard control, OCR, LLM routing, code execution) is **adapted from OpenInterpreter** (MIT-licensed, https://github.com/OpenInterpreter/open-interpreter). OI's code has been copied into this repo under `aida/engine/`, renamed, and is being customized. Proper MIT attribution is in the LICENSE file.

The **application layer** (PyQt6 GUI, controller, mode manager, teach mode, safety controls) is original work.

## Tech Stack

- **OS:** Windows 11 only (do not waste effort on cross-platform support)
- **Language:** Python 3.11
- **GUI:** PyQt6
- **Engine:** Adapted OpenInterpreter code
- **Primary LLM:** Gemma 4 via Google AI Studio API (free tier)
- **Fallback LLM:** Gemini 2.5 Flash (`gemini/gemini-2.5-flash`) if Gemma 4 has tool-calling issues
- **LLM routing:** LiteLLM (already used by OI)
- **OCR:** Tesseract + EasyOCR (from OI)
- **UI automation:** PyAutoGUI (from OI)

## Target Folder Structure

```
AIDA/
├── aida/
│   ├── __init__.py
│   ├── engine/
│   │   ├── __init__.py
│   │   ├── core.py
│   │   ├── llm/
│   │   ├── computer/
│   │   └── utils/
│   ├── gui/
│   │   ├── __init__.py
│   │   ├── main_window.py
│   │   ├── chat_panel.py
│   │   ├── screenshot_viewer.py
│   │   ├── action_log.py
│   │   ├── settings_dialog.py
│   │   └── styles.qss
│   ├── controller/
│   │   ├── __init__.py
│   │   ├── agent_controller.py
│   │   ├── mode_manager.py
│   │   └── teach_mode.py
│   └── config/
│       ├── __init__.py
│       ├── settings.py
│       └── prompts.py
├── assets/
├── tests/
│   └── test_engine.py
├── main.py
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── LICENSE
└── PROJECT_PLAN.md
```

**Folder purposes:**

- `aida/engine/` — copied and renamed from OpenInterpreter
- `aida/gui/` — original PyQt6 code (yours)
- `aida/controller/` — bridges GUI and Engine (yours)
- `aida/config/` — settings and prompts (yours)
- `main.py` — app entry point

## Three-Day Plan

### Day 1 (Thursday April 24) — Foundation

- Set up Python venv
- Copy OI source into `aida/engine/`, rename imports from `interpreter` to `aida.engine`
- Delete OI's CLI code (`terminal_interface/`), server code, and other unneeded modules
- Install minimum deps, verify engine runs via `tests/test_engine.py`
- Create empty PyQt6 main window with dark theme, launches via `python main.py`
- Initial git commit

### Day 2 (Friday April 25) — Core GUI

- Build chat panel (user input + streaming agent messages)
- Build screenshot viewer panel (live screenshot preview)
- Build action log panel (tool calls, code execution, timestamps)
- Build `AgentController` (QThread) that runs engine and emits Qt signals for each stream chunk
- Wire chunks to correct panels based on `type` field (message to chat, image to viewer, code to log)
- Start/Stop/Pause buttons with proper thread handling
- Confirmation dialog before code execution
- Settings dialog with API key input, mode toggle, model selector

### Day 3 (Saturday April 26) — Polish + Teach Mode + Demo Prep

- Teach mode: record a workflow, name it, save it, replay it
- Dark theme polish (Claude Computer Use aesthetic)
- Error handling (bad API key, no internet, user cancel mid-task)
- Pre-made demo command buttons (5 tested commands ready to click)
- Record backup demo video
- Final `README.md` with screenshots
- Rehearse 5-minute demo flow

## Coding Conventions

- **Python style:** Follow PEP 8, use type hints where it adds clarity
- **GUI threading:** Engine runs in `QThread`, never block the main thread
- **Signals/slots:** Use Qt signals for engine to UI communication, never direct method calls
- **No new libraries:** Don't add new dependencies unless absolutely necessary
- **Comments:** Docstrings on public methods only. No inline comment spam
- **Error handling:** Every engine call wrapped in try/except that emits an error signal to UI; never let the app crash

## Rules for Claude Code (ALWAYS FOLLOW)

1. **Never run the app automatically** — ask the user to run and report results
2. **Ask before deleting anything** in `aida/engine/` — some files have non-obvious dependencies
3. **Confirm before installing new pip packages** — we want a minimal dep list
4. **Test incrementally** — after each feature, ask user to manually verify
5. **One feature at a time** — do not bundle multiple features in one response
6. **When uncertain, ask** rather than guessing — bad guesses cost time
7. **Commit after each working feature** — clear commit messages like `feat(gui): add chat panel with streaming`
8. **Do not modify `PROJECT_PLAN.md`** unless the user explicitly asks
9. **Windows-only paths** — use `pathlib.Path`, never hardcode forward-slashes
10. **Respect the 3-day deadline** — if a task is taking too long, suggest a simpler path

## Current Status

**Day 1 — starting now.** No code written yet. OI source is available in the user's downloads but not yet copied into this project.

## Known Risks

- Gemma 4 function-calling format may differ from Gemini's — fallback to `gemini-2.5-flash` if tool calls fail
- OI's dependencies are heavy (especially `litellm`, `easyocr`) — first install will take 5-10 minutes
- PyAutoGUI needs Windows focus to work — demo on review day must be on a real Windows machine, not RDP/screen-shared
- OI has a `server.py` and websocket code we DON'T need — deleting it saves complexity but may break some internal imports; test carefully