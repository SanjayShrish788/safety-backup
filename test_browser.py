import sys, os
sys.path.insert(0, '.')
os.environ['INTERPRETER_TERMINAL_INPUT_PATIENCE'] = '300'
from dotenv import load_dotenv
load_dotenv()

from aida.engine.core import OpenInterpreter

engine = OpenInterpreter(auto_run=True, disable_telemetry=True, conversation_history=False)
engine.llm.model = os.getenv('AIDA_MODEL', 'gpt-4o-mini')
engine.llm.api_key = os.getenv('OPENAI_API_KEY', '')

tests = [
    ('TEST 1', 'Open the browser and go to google.com'),
    ('TEST 2', 'Go to GitHub and search for open source AI agents'),
    ('TEST 3', 'Go to YouTube and find top 3 Python tutorials'),
]

for name, prompt in tests:
    print(f'\n{"="*50}')
    print(f'{name}: {prompt}')
    print('='*50)
    result = engine.computer.run('python', f'''
import sys; sys.path.insert(0, ".")
from aida.engine.browser_tool import browser_task
r = browser_task("{prompt}")
print("RESULT:", r[:400])
''')
    for i in result:
        c = i.get('content','')
        if c and '##active_line' not in str(c):
            print(str(c)[:500])

print('\nALL TESTS DONE')
print('Check Edge - all 3 tabs should still be open!')
