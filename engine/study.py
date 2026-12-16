"""Study: the Phase IV experiment logger (5 users x 2 techniques x 4 tasks), for the ANOVA.

The operator types commands on the Mac while the engine runs. The logger switches the technique
for every part (a `mode` message through the hub), times each task from `go` until the app
reaches the task's goal, counts errors, and appends one row per task to
Paper/experiments/trials.csv, the input of Paper/experiments/anova.py.

  user 3              who is being tested (1..5); prints which technique they do first
  tech gesture        A: MediaPipe hand gestures only    (YOLO object input off)
  tech object         B: YOLO object input only          (hand gestures and hand cursor off)
  go confirm          task 1: confirm a value      done on a thumbs up (gesture) / an object action (object)
  go pick             task 2: pick an exercise     done when the app reaches 03 Step back
  go start            task 3: start a set          done when the app reaches 04 Live set
  go end              task 4: end the workout      done when the app reaches the Workout saved screen
  done                you saw the goal reached but the logger did not (e.g. the object was not recognised)
  x                   count an error yourself (the user repeated an input, nothing happened...)
  abort               drop the current task
  rate 4              satisfaction 1..5 for the LAST task: ask the user after every task
  tech both           back to normal use after the study

Automatic error count (gesture technique): every hand gesture that fired during the task but was
not the thumbs up the task needed. Anything else is counted with `x`.
Order (counterbalanced): users 1, 3, 5 do gesture first; users 2, 4 do object first.
Run in its own terminal:  python engine/study.py
"""

import csv
import os
import threading
import time
from pathlib import Path

from link import Link

OUT = Path(os.environ.get("STUDY_CSV") or Path(__file__).parent.parent / "Paper" / "experiments" / "trials.csv")
FIELDS = ["user", "technique", "task", "time_s", "errors", "satisfaction"]


def _event(m, type_):
    return m.get("kind") == "event" and m["event"].get("type") == type_


def _screen(m, id_):
    return m.get("kind") == "screen" and m.get("id") == id_


# task -> (function that says whether a hub message completes it, given the technique)
GOALS = {
    "confirm": lambda m, tech: (_event(m, "gesture") and m["event"].get("g") == "thumbsUp")
    if tech == "gesture"
    else (_event(m, "action") and m["event"].get("source") == "object"),
    "pick": lambda m, tech: _screen(m, "03"),
    "start": lambda m, tech: _screen(m, "04"),
    "end": lambda m, tech: _screen(m, "end"),
}


class Study:
    def __init__(self, link=None):
        self.link = link or Link("study")
        self.user, self.tech = "", "both"
        self.task, self.t0, self.errors = None, 0.0, 0
        self.pending: dict | None = None  # the last finished task, waiting for its rating
        self.lock = threading.Lock()  # the listener thread and the typing thread share the state above
        threading.Thread(target=self.listen, daemon=True).start()

    def listen(self):
        for m in self.link.messages():
            with self.lock:
                if not self.task:
                    continue
                if GOALS[self.task](m, self.tech):
                    self.finish()
                elif self.tech == "gesture" and _event(m, "gesture") and m["event"].get("g") != "thumbsUp":
                    self.errors += 1  # an input fired that was not the one the task needed
                    print(f"  error (gesture {m['event']['g']}): {self.errors}")

    def finish(self):
        row = {"user": self.user, "technique": self.tech, "task": self.task,
               "time_s": round(time.monotonic() - self.t0, 2), "errors": self.errors, "satisfaction": ""}
        self.pending, self.task = row, None
        print(f"  DONE {row['task']}: {row['time_s']} s, {row['errors']} errors. Ask the user 1-5, then type: rate N")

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
            if cmd == "user" and arg.isdigit():
                self.user = arg
                first = "gesture" if int(arg) % 2 else "object"
                print(f"user {arg}: does {first} first, then {'object' if first == 'gesture' else 'gesture'}")
            elif cmd == "tech" and arg in ("gesture", "object", "both"):
                self.tech = arg
                self.link.send({"kind": "mode", "technique": arg})
                print(f"technique: {arg}")
            elif cmd == "go" and arg in GOALS:
                if not self.user or self.tech == "both":
                    return print("set `user N` and `tech gesture|object` first")
                if self.pending:
                    return print(f"rate the last task first (rate 1-5): {self.pending['task']}")
                self.task, self.t0, self.errors = arg, time.monotonic(), 0
                print(f"GO {arg} (user {self.user}, {self.tech})")
            elif cmd == "done" and self.task:
                self.finish()
            elif cmd == "x" and self.task:
                self.errors += 1
                print(f"  error (counted by hand): {self.errors}")
            elif cmd == "abort":
                self.task = None
                print("aborted")
            elif cmd == "rate" and self.pending and arg.isdigit() and 1 <= int(arg) <= 5:
                row, self.pending = self.pending, None
                row["satisfaction"] = int(arg)
                self.write(row)
                print(f"  saved to {OUT.name}: {row}")
            else:
                print(__doc__)


if __name__ == "__main__":
    study = Study()
    print("study logger ready. Type `help` for commands, Ctrl+C to quit.")
    while True:
        try:
            study.command(input("> "))
        except (EOFError, KeyboardInterrupt):
            break
