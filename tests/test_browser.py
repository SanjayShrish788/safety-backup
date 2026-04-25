import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from aida.engine.browser_tool import browser_open, browser_get_text, browser_close


result = browser_open("https://example.com")
print(f"Navigate: {result}")

import time

time.sleep(2)

text = browser_get_text()
print(f"Page text (first 200 chars): {text[:200]}")

browser_close()
print("Browser closed cleanly")
