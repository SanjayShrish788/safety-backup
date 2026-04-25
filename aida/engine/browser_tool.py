"""
Browser tool - routes to browser_agent.
"""

try:
    from aida.controller.browser_agent import (
        browser_task,
        browser_close,
        browser_is_connected,
        create_email_summary_doc,
        create_report_doc,
        get_page,
        take_screenshot
    )
    _BROWSER_AVAILABLE = True
except Exception as e:
    print(f"Browser tool import error: {e}")
    _BROWSER_AVAILABLE = False

    def browser_task(task, **kwargs):
        return f"Browser not available: {e}"

    def browser_is_connected():
        return False

    def browser_close():
        return "Browser not available"

    def create_email_summary_doc(s, e, su):
        return "Browser not available"

    def create_report_doc(t, c, f=None):
        return "Browser not available"

__all__ = [
    'browser_task',
    'browser_close',
    'browser_is_connected',
    'create_email_summary_doc',
    'create_report_doc',
    '_BROWSER_AVAILABLE'
]
