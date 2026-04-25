# AIDA Demo Script

Use these exact commands from the AIDA input bar.

## 1. Screenshot
Command:
```text
Take a screenshot and describe what you see
```
Expected:
AIDA asks for code approval, captures the screen, updates the Live Screen panel, and replies with a short visual description.

## 2. Notepad
Command:
```text
Open Notepad and type 'Hello from AIDA'
```
Expected:
AIDA asks for code approval, opens Notepad, types `Hello from AIDA`, and reports completion.

## 3. Current Time
Command:
```text
What's the current time and date?
```
Expected:
AIDA runs Python instead of guessing and returns the current local date and time.

## 4. Desktop Files
Command:
```text
List all files on my Desktop
```
Expected:
AIDA detects the Desktop using `C:\Users\ssanj\OneDrive\Desktop` first, then lists the files it finds.

## 5. Calculator
Command:
```text
Open Calculator
```
Expected:
AIDA asks for code approval, launches Windows Calculator with `calc.exe`, and reports completion.

## Demo Notes
- Use a real `OPENAI_API_KEY` in `.env`; the placeholder key will fail with `401 invalid_api_key`.
- For fastest demos, click `Auto-allow` on the first low-risk confirmation dialog.
- Keep the Action Log visible while demoing so viewers can see code, output, and task completion status.
