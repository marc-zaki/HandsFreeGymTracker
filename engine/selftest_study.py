"""No-camera test for study.py through the real hub: fake parts send events and screens, the
logger must time tasks, count errors, switch the technique and write correct CSV rows.
Run:  python engine/selftest_study.py"""

import csv
import json
import os
import socket
import tempfile
import threading
import time

OUT = os.path.join(tempfile.mkdtemp(), "trials.csv")
os.environ["STUDY_CSV"] = OUT  # never touch the real trials.csv

import hub
import link
import study

fails = 0


def check(name, ok):
    global fails
    fails += not ok
    print(("  ok   " if ok else "  FAIL ") + name)


class Fake:
    def __init__(self, role, port):
        self.got = []
        self.sock = socket.create_connection(("127.0.0.1", port))
        self.send(kind="hello", role=role)
        threading.Thread(target=self._read, daemon=True).start()

    def send(self, **m):
        self.sock.sendall((json.dumps(m) + "\n").encode())

    def _read(self):
        buf = b""
        while chunk := self.sock.recv(65536):
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self.got.append(json.loads(line))


server = hub.make_server(0)
link.PORT = server.getsockname()[1]
threading.Thread(target=hub.serve, args=(server,), daemon=True).start()
pose, bridge = Fake("pose", link.PORT), Fake("bridge", link.PORT)
s = study.Study()
time.sleep(0.4)


def rows():
    return list(csv.DictReader(open(OUT))) if os.path.exists(OUT) else []


def wait(t=0.4):
    time.sleep(t)


s.command("user 3")
s.command("go pick")
check("go is refused before a technique is chosen", s.task is None)
s.command("tech gesture")
wait()
check("tech sends a mode message to the other parts", {"kind": "mode", "technique": "gesture"} in pose.got)

# task 1: confirm, gesture. two wrong gestures, then the thumbs up
s.command("go confirm")
time.sleep(0.6)
pose.send(kind="event", event={"type": "gesture", "g": "swipeL"})
pose.send(kind="event", event={"type": "gesture", "g": "palm"})
pose.send(kind="event", event={"type": "hand", "x": 0.5, "y": 0.5})  # the cursor is not an error
wait()
check("wrong gestures counted as errors (cursor is not)", s.errors == 2)
pose.send(kind="event", event={"type": "gesture", "g": "thumbsUp"})
wait()
check("thumbs up finishes the task", s.task is None and s.pending and s.pending["task"] == "confirm")
check("time is measured (>= 0.6 s)", s.pending["time_s"] >= 0.6)
s.command("go pick")
check("next go is refused until the last task is rated", s.task is None)
s.command("rate 5")
r = rows()
check("rate writes one row with all six columns", len(r) == 1 and list(r[0]) == study.FIELDS)
check("row content is right", (r[0]["user"], r[0]["technique"], r[0]["task"], r[0]["errors"], r[0]["satisfaction"]) == ("3", "gesture", "confirm", "2", "5"))

# task 2: pick, ends on screen 03, a hand error counted with x
s.command("go pick")
s.command("x")
bridge.send(kind="screen", id="02")
wait()
check("another screen does not finish it", s.task == "pick")
bridge.send(kind="screen", id="03")
wait()
s.command("rate 4")
check("pick ends on screen 03 with 1 manual error", rows()[1]["task"] == "pick" and rows()[1]["errors"] == "1")

# object technique: confirm ends on an object action, `done` can force it
s.command("tech object")
s.command("go confirm")
pose.send(kind="event", event={"type": "gesture", "g": "thumbsUp"})
wait()
check("in object mode a gesture does not finish or count", s.task == "confirm" and s.errors == 0)
pose.send(kind="event", event={"type": "action", "source": "object", "move": "raise", "score": 0.9})
wait()
check("an object action finishes the confirm task", s.task is None and s.pending["technique"] == "object")
s.command("rate 3")
s.command("go start")
s.command("done")
s.command("rate 2")
check("`done` finishes a task the operator saw succeed", rows()[3]["task"] == "start" and rows()[3]["satisfaction"] == "2")

s.command("go end")
s.command("abort")
check("abort drops the task and writes nothing", s.task is None and len(rows()) == 4)
s.command("rate 5")
check("rating with nothing pending writes nothing", len(rows()) == 4)

with open(OUT) as f:
    check("the CSV has one header and 4 rows", len(f.read().strip().splitlines()) == 5)

print("\nALL GOOD" if not fails else f"\n{fails} FAILED")
raise SystemExit(1 if fails else 0)
