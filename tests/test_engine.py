"""
Smoke test: load engine, send one prompt, print the response.
Run with: .\.venv\Scripts\python.exe tests/test_engine.py
"""
import os
import sys
import pathlib

# Make sure 'aida' is importable from the workspace root
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from dotenv import load_dotenv
load_dotenv()

api_key = os.getenv("GEMINI_API_KEY")
if not api_key:
    print("ERROR: GEMINI_API_KEY not found. Create a .env file with GEMINI_API_KEY=<your key>.")
    sys.exit(1)

print("Importing engine...")
try:
    from aida.engine.core import OpenInterpreter
except Exception as e:
    print(f"ERROR: Failed to import engine: {e}")
    sys.exit(1)

print("Creating engine instance...")
try:
    engine = OpenInterpreter(
        auto_run=True,
        disable_telemetry=True,
        conversation_history=False,
    )
    engine.llm.model = "gemini/gemini-2.5-flash"
    engine.llm.api_key = api_key
except Exception as e:
    print(f"ERROR: Failed to create engine instance: {e}")
    sys.exit(1)

print("Sending prompt...")
try:
    response = engine.chat(
        message="Say hello in one word. Do not run any code.",
        display=False,
        stream=False,
    )
    print("\n--- Engine response ---")
    for msg in response:
        if msg.get("type") == "message":
            print(msg.get("content", ""))
    print("--- End of response ---")
except Exception as e:
    print(f"ERROR during chat: {e}")
    import traceback
    traceback.print_exc()
    sys.exit(1)
