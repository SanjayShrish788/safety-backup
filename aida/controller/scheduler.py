"""Background scheduler for executing delayed or repeating tasks autonomously."""
import time
import schedule
import threading
from typing import Callable

class AidaScheduler:
    def __init__(self):
        self._running = False
        self._thread = None
        self._callback: Callable[[str], None] = None

    def start(self, callback: Callable[[str], None]):
        if self._running:
            return
        self._callback = callback
        self._running = True
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()
        print("[Scheduler] Background polling thread started.")

    def stop(self):
        self._running = False
        if self._thread:
            self._thread.join()

    def _run_loop(self):
        while self._running:
            schedule.run_pending()
            time.sleep(1)

    def _execute_task(self, prompt: str):
        print(f"[Scheduler] Triggering task: {prompt}")
        if self._callback:
            self._callback(prompt)

    def schedule_task(self, time_string: str, prompt: str):
        """
        Dynamically schedule a task. 
        Examples: 
        - schedule_task("every 10 minutes", "Check email")
        - schedule_task("day at 09:00", "Read news")
        """
        time_string = time_string.lower().strip()
        
        try:
            if time_string.startswith("every"):
                parts = time_string.replace("every", "").strip().split()
                if len(parts) >= 2:
                    val = int(parts[0])
                    unit = parts[1]
                    if "second" in unit:
                        schedule.every(val).seconds.do(self._execute_task, prompt)
                    elif "minute" in unit:
                        schedule.every(val).minutes.do(self._execute_task, prompt)
                    elif "hour" in unit:
                        schedule.every(val).hours.do(self._execute_task, prompt)
                    elif "day" in unit:
                        schedule.every(val).days.do(self._execute_task, prompt)
            elif "day at" in time_string:
                time_val = time_string.split("at")[1].strip()
                schedule.every().day.at(time_val).do(self._execute_task, prompt)
            else:
                # Fallback run once in 5 seconds
                schedule.every(5).seconds.do(self._execute_task, prompt)
                
            print(f"[Scheduler] Registered: '{prompt}' for '{time_string}'")
            return f"Successfully scheduled task '{prompt}' for {time_string}"
        except Exception as e:
            return f"Failed to schedule: {e}"

_scheduler_instance = None

def get_scheduler() -> AidaScheduler:
    global _scheduler_instance
    if _scheduler_instance is None:
        _scheduler_instance = AidaScheduler()
    return _scheduler_instance
