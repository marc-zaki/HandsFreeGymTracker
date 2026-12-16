"""No-camera test for profiles.py: CRUD, progress after a restart, heatmap totals, and the whole
path phone -> hub -> profiles -> phone.   Run:  python engine/selftest_profiles.py"""

import importlib
import json
import os
import socket
import tempfile
import threading
import time

os.environ["PROFILES_DIR"] = tempfile.mkdtemp()  # never touch real profiles

import hub
import link
import profiles

fails = 0


def check(name: str, ok: bool) -> None:
    global fails
    fails += not ok
    print(("  ok   " if ok else "  FAIL ") + name)


SET = {"exercise": "squat", "reps": ["ok", "ok", "warn", "fault"], "faults": [None, None, "depth", "kneesOut"],
       "formScore": 62, "moves": ["squat"] * 4}

# ---- Create / Read
check("read of an unknown name is None", profiles.read("Sara") is None)
p = profiles.create("Sara")
check("create writes a file", profiles.read("Sara")["name"] == "Sara")
check("a new profile is not a returning user", profiles.summary(p)["returning"] is False)

# ---- Update
profiles.update("Sara", height=168, weight=61)
profiles.update("Sara", set=SET)
profiles.update("Sara", set=dict(SET, reps=["ok"] * 8, formScore=100))
s = profiles.summary(profiles.read("Sara"))
check("height/weight saved", (s["height"], s["weight"]) == (168, 61))
check("two sets saved, 12 reps in total", (s["totalSets"], s["totalReps"]) == (2, 12))
check("sets today counted and last exercise kept", (s["setsToday"], s["lastExercise"]) == (2, "squat"))
check("now a returning user", s["returning"] is True)
check("set stores faults and form score", profiles.read("Sara")["sessions"][0]["sets"][0]["faults"][3] == "kneesOut")

# ---- Progress memory: survives a "restart" (module reloaded, only the file remains)
profiles.update("Sara", screen="05")
importlib.reload(profiles)
s = profiles.summary(profiles.read("Sara"))
check("after a restart: last screen is 05 and 2 sets today", (s["lastScreen"], s["setsToday"]) == ("05", 2))
old = profiles.read("Sara")
old["last"]["date"] = "2000-01-01"  # the same profile, read on another day
check("another day: no mid-workout resume, history kept",
      (profiles.summary(old)["lastScreen"], profiles.summary(old)["totalSets"]) == ("", 2))

# ---- Heatmap totals add up
profiles.update("Sara", heatmap={"04": [1, 0, 0, 2, 0, 0, 0, 0, 0, 0, 0, 4]})
profiles.update("Sara", heatmap={"04": [1, 1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1], "02": [5] * 12})
hm = profiles.read("Sara")["heatmap"]
check("heatmap counts add up per cell", hm["04"][0] == 2 and hm["04"][1] == 1 and hm["04"][11] == 5)
check("heatmap grand total is right (7 + 3 + 60)", sum(map(sum, hm.values())) == 70)
profiles.update("Sara", mood="happy")
profiles.update("Sara", mood="happy")
check("moods are counted", profiles.read("Sara")["moods"] == {"happy": 2})

# ---- Delete
profiles.create("Omar")
check("list shows both people", profiles.all_names() == ["Omar", "Sara"])
check("delete removes the profile", profiles.delete("Omar") and profiles.read("Omar") is None)
check("deleting twice is harmless", profiles.delete("Omar") is False)
check("no half-written .tmp file left behind", not list(profiles.STORE.glob("*.tmp")))

# ---- Through the real hub: phone -> hub -> profiles -> phone
server = hub.make_server(0)
link.PORT = server.getsockname()[1]
threading.Thread(target=hub.serve, args=(server,), daemon=True).start()
threading.Thread(target=profiles.run, daemon=True).start()
bridge = socket.create_connection(("127.0.0.1", link.PORT))
got = []


def reader():
    buf = b""
    while chunk := bridge.recv(65536):
        buf += chunk
        while b"\n" in buf:
            line, buf = buf.split(b"\n", 1)
            got.append(json.loads(line))


threading.Thread(target=reader, daemon=True).start()


def phone(**m):
    bridge.sendall((json.dumps(m) + "\n").encode())
    time.sleep(0.4)


bridge.sendall(b'{"kind":"hello","role":"bridge"}\n')
time.sleep(0.5)
phone(kind="profile", op="login", name="Sara")
loaded = [m["event"] for m in got if m.get("kind") == "event" and m["event"]["type"] == "profile:loaded"]
check("login -> phone gets profile:loaded for Sara", bool(loaded) and loaded[-1]["name"] == "Sara")
check("loaded event carries her saved history", loaded[-1]["totalSets"] == 2 and loaded[-1]["height"] == 168)
phone(kind="screen", id="04", exercise="curl")
phone(kind="profile", op="update", set=dict(SET, exercise="curl"))
check("a set sent by the phone is stored", profiles.summary(profiles.read("Sara"))["totalSets"] == 3)
check("the screen message updated the last exercise", profiles.read("Sara")["last"]["exercise"] == "curl")
phone(kind="profile", op="login", name="Newbie")
check("a new name is created on login", profiles.read("Newbie") is not None)
phone(kind="profile", op="delete")
check("delete from the phone removes the logged-in profile", profiles.read("Newbie") is None)
check("...and nobody else's", profiles.read("Sara") is not None)

print("\nALL GOOD" if not fails else f"\n{fails} FAILED")
raise SystemExit(1 if fails else 0)
