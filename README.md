# AIDA

AIDA is an AI-powered Windows 11 desktop agent built with PyQt6. It accepts natural-language commands, streams responses into a native dark-themed chat UI, and can operate the desktop through screenshots, OCR, mouse and keyboard automation, file operations, app launching, and Python code execution.

![AIDA desktop app](screenshots/screenshot_20260425_021505.png)

## Features

- Native PyQt6 desktop UI with chat, live screen preview, and action log
- LiteLLM-backed OpenAI model support, defaulting to `gpt-4o-mini`
- Code execution confirmation dialog with LOW, MEDIUM, and HIGH risk labels
- Screenshot capture and visual feedback in the Live Screen panel
- Teach Mode for recording and replaying saved workflows
- Quick demo buttons for screenshots, Notepad, system info, Desktop files, and current time

## Setup

1. Create and activate the virtual environment.
2. Install dependencies:
```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```
3. Create `.env` from `.env.example` and add your API key:
```env
OPENAI_API_KEY=sk-...
AIDA_MODEL=gpt-4o-mini
```

## Run

```powershell
.\.venv\Scripts\python.exe main.py
```

## Test

```powershell
.\.venv\Scripts\python.exe tests\test_engine.py
```

## Demo Commands

- `Take a screenshot and describe what you see`
- `Open Notepad and type 'Hello from AIDA'`
- `What's the current time and date?`
- `List all files on my Desktop`
- `Open Calculator`

See [demo_script.md](demo_script.md) for expected outputs.

## Tech Stack

- Python 3.11
- PyQt6
- LiteLLM
- OpenAI `gpt-4o-mini`
- PyAutoGUI
- Pillow
- pytesseract

## Attribution

Engine adapted from OpenInterpreter (MIT).
