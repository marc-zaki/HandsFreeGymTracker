"""Study: the Phase IV experiment logger (5 users x 2 techniques x 4 tasks), for the ANOVA.

The operator types commands on the Mac; the logger switches the technique for every part, times
each task from "go" until the app reaches the task's goal, and counts errors: inputs that fired
during the task but were not the one the task needed. Rows are appended to
Paper/experiments/trials.csv, the input of Paper/experiments/anova.py.

  user 3              who is being tested (1..5)
  tech gesture        A: MediaPipe hand gestures only     (YOLO object input switched off)
  tech object         B: YOLO object input only           (hand gestures switched off)
  go confirm          task 1: confirm a value      ends on a thumbs up / object raise
  go pick             task 2: pick an exercise     ends when the app reaches 03 Step back
  go start            task 3: start a set          ends when the app reaches 04 Live set
  go end              task 4: end the workout      ends on the Workout saved screen
  x                   count an error by hand (e.g. the user had to repeat because nothing happened)
  abort               drop the current task
  rate 4              satisfaction 1..5 for the LAST task (asked to the user after each task)
  tech both           back to normal use after the study

Order: users 1, 3, 5 do gesture first; users 2, 4 do object first (counterbalanced).
Run (in its own terminal, while the engine runs):  python engine/study.py
"""

import csv
import threading
import time
from pathlib import Path

from link import Link

OUT = Path(__file__).parent.parent / "Paper" / "experiments" / "trials.csv"
FIELDS = ["user", "technique", "task", "time_s", "errors", "satisfaction"]
GOALS = {  # task -> how the app shows it is done
    "confirm": lambda m: m.get("kind") == "event" and m["event"].get("type") == "gesture" and m["event"].get("g") == "thumbsUp",
    "pick": lambda m: m.get("kind") == "screen" and m.get("id") == "03",
    "start": lambda m: m.get("kind") == "screen" and m.get("id") == "04",
    "end": lambda m: m.get("kind") == "screen" and m.get("id") == "end",
}


class Study:
    def __init__(self):
        self.link = Link("study")
        self.user, self.tech = "", "both"
        self.task, self.t0, self.errors = None, 0.0, 0
        self.rows: list[dict] = []
        self.lock = threading.Lock()
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for m in self.link.messages():
            with self.lock:
                if not self.task:
                    continue
                if GOALS[self.task](m):
                    self.finish()
                elif m.get("kind") == "event" and m["event"].get("type") == "gesture" and m["event"].get("g") not in ("point", "swipeL", "swipeR"):
                    self.errors += 1  # an input fired that did not complete the task
                    print(f"  error ({m['event']['g']}): {self.errors}")

    def finish(self):
        row = {"user": self.user, "technique": self.tech, "task": self.task, "time_s": round(time.time() - self.t0, 2), "errors": self.errors, "satisfaction": ""}
        self.rows.append(row)
        print(f"  DONE {self.task}: {row['time_s']} s, {self.errors} errors. Ask the user: 1-5?  then type: rate N")
        self.task = None

    def write(self, row: dict):
        new = not OUT.exists() or OUT.stat().st_size == 0
        OUT.parent.mkdir(parents=True, exist_ok=True)
        with OUT.open("a", newline="") as f:
            w = csv.DictWriter(f, FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)

    def command(self, line: str):
        parts = line.split()
        if not parts:
            return
        cmd, arg = parts[0], (parts[1] if len(parts) > 1 else "")
        with self.lock:
            if cmd == "user":
                self.user = arg
                print(f"user {arg}")
            elif cmd == "tech" and arg in ("gesture", "object", "both"):
                self.tech = arg
                self.link.send({"kind": "mode", "technique": arg})
                print(f"technique: {arg}")
            elif cmd == "go" and arg in GOALS:
                if not self.user or self.tech == "both":
                    return print("set user and tech (gesture/object) first")
                self.task, self.t0, self.errors = arg, time.time(), 0
                print(f"GO {arg} (user {self.user}, {self.tech})")
            elif cmd == "x" and self.task:
                self.errors += 1
                print(f"  error (manual): {self.errors}")
            elif cmd == "abort":
                self.task = None
                print("aborted")
            elif cmd == "rate" and self.rows and arg.isdigit() and 1 <= int(arg) <= 5:
                row = self.rows.pop()
                row["satisfaction"] = int(arg)
                self.write(row)
                print(f"  saved to {OUT.name}: {row}")
            else:
                print(__doc__)


if __name__ == "__main__":
    s = Study()
    print("study logger ready. Type 'help' for commands.")
    while True:
        try:
            s.command(input("> "))
        except (EOFError, KeyboardInterrupt):
            break
