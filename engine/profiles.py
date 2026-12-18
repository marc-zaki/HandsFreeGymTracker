"""Profiles: the user profile store (CRUD), one JSON file per person in engine/profiles/.

What is stored (Phase IV: "CRUD content based on the context" and "keep track of user progress"):
  name, height, weight                       from voice setup
  last {screen, exercise, sets_today, date}  where the user got to, so a returning user resumes there
  sessions [{date, sets [...]}]              every set: exercise, reps, form score, faults, DollarPy verdicts
  heatmap {screen id: [12 counts]}           where the user looked (3 x 4 grid), for the adaptive layout
  moods {label: count}                       facial expressions seen, for the summary

  Create   the first time a name logs in
  Read     at every login: the phone gets  profile:loaded {...}  and adapts (skip setup, resume, greeting)
  Update   after every set, every screen change, and every heatmap / mood report
  Delete   from the phone (end screen, thumbs down twice) or:  python profiles.py delete <name>

Run as a part:    python engine/profiles.py
Command line:     python engine/profiles.py list | show <name> | delete <name>

"""

import json
import os
import sys
import time
from datetime import date
from pathlib import Path

# Tests point PROFILES_DIR at a temporary folder so they never touch real profiles.
STORE = Path(os.environ.get("PROFILES_DIR") or Path(__file__).parent / "profiles")
CELLS = 12  # gaze heatmap: 3 columns x 4 rows

# How often the in-memory gaze counts are written to disk, at most. Counting
# happens in memory every frame; disk writes are batched so a 12 fps stream does
# not hammer the profile file. Flushed early on screen change / login / exit too.
FLUSH_EVERY = 5.0  # seconds


def _path(name: str) -> Path:
    safe = "".join(c for c in name.lower() if c.isalnum() or c in "-_") or "unknown"
    return STORE / f"{safe}.json"


# ---------- CRUD ----------

def create(name: str) -> dict:
    p = {
        "name": name,
        "created": time.strftime("%Y-%m-%d %H:%M"),
        "updated": time.strftime("%Y-%m-%d %H:%M"),
        "height": 0,
        "weight": 0,
        "last": {"screen": "", "exercise": "", "sets_today": 0, "date": ""},
        "sessions": [],
        "heatmap": {},
        "moods": {},
    }
    save(p)
    return p


def read(name: str) -> dict | None:
    f = _path(name)
    return json.loads(f.read_text()) if f.exists() else None


def save(p: dict) -> None:
    STORE.mkdir(exist_ok=True)
    p["updated"] = time.strftime("%Y-%m-%d %H:%M")
    # Write a temp file, then swap it in: a crash mid-write can never leave half a profile.
    tmp = _path(p["name"]).with_suffix(".tmp")
    tmp.write_text(json.dumps(p, indent=1))
    os.replace(tmp, _path(p["name"]))


def update(name: str, **changes) -> dict:
    p = read(name) or create(name)
    today = date.today().isoformat()
    if "set" in changes:  # one finished set
        s = changes.pop("set")
        if not p["sessions"] or p["sessions"][-1]["date"] != today:
            p["sessions"].append({"date": today, "sets": []})
        p["sessions"][-1]["sets"].append(s)
        p["last"].update(exercise=s.get("exercise", ""), sets_today=len(p["sessions"][-1]["sets"]), date=today)
    if "screen" in changes:
        p["last"].update(screen=changes.pop("screen"), date=today)
    if changes.get("exercise"):
        p["last"].update(exercise=changes.pop("exercise"), date=today)
    if "heatmap" in changes:  # {screen: [12 counts]} gathered this session: added to the totals
        for screen, counts in changes.pop("heatmap").items():
            old = p["heatmap"].get(screen, [0] * CELLS)
            p["heatmap"][screen] = [a + b for a, b in zip(old, counts)]
    if "mood" in changes:
        m = changes.pop("mood")
        p["moods"][m] = p["moods"].get(m, 0) + 1
    for k in ("height", "weight"):
        if changes.get(k):
            p[k] = changes[k]
    save(p)
    return p


def delete(name: str) -> bool:
    f = _path(name)
    if f.exists():
        f.unlink()
        return True
    return False


def all_names() -> list[str]:
    return sorted(json.loads(f.read_text())["name"] for f in STORE.glob("*.json")) if STORE.exists() else []


def summary(p: dict) -> dict:
    """What the phone needs at login (the profile:loaded event)."""
    today = date.today().isoformat()
    sets = [s for sess in p["sessions"] for s in sess["sets"]]
    same_day = p["last"].get("date") == today
    return {
        "name": p["name"],
        "height": p["height"],
        "weight": p["weight"],
        "returning": bool(p["sessions"]) or bool(p["height"]),
        "lastScreen": p["last"]["screen"] if same_day else "",
        "lastExercise": p["last"]["exercise"],
        "setsToday": p["last"]["sets_today"] if same_day else 0,
        "totalSets": len(sets),
        "totalReps": sum(len(s.get("reps", [])) for s in sets),
        "heatmap": p["heatmap"],
    }


# ---------- gaze heatmap accumulator (NEW) ----------

class GazeHeatmap:
    """Counts gaze cells per screen in memory. Pure and unit-testable.

    add() validates the cell (an int 0..CELLS-1) and that a screen is known;
    take() returns the accumulated {screen: [12 counts]} and clears it, ready to
    hand to update(name, heatmap=...).
    """

    def __init__(self, cells: int = CELLS):
        self.cells = cells
        self.pending: dict[str, list[int]] = {}

    def add(self, screen, cell) -> bool:
        # Reject non-ints (and bool, which is an int subclass) and out-of-range.
        if isinstance(cell, bool) or not isinstance(cell, int):
            return False
        if not (0 <= cell < self.cells):
            return False
        if not screen:  # no current screen -> cannot attribute the look
            return False
        row = self.pending.setdefault(screen, [0] * self.cells)
        row[cell] += 1
        return True

    def take(self) -> dict[str, list[int]]:
        out, self.pending = self.pending, {}
        return out

    def empty(self) -> bool:
        return not self.pending


# ---------- hub part ----------

def new_state() -> dict:
    return {"current": "", "screen": "", "heat": GazeHeatmap(), "last_flush": time.time()}


def _flush(st: dict, now: float | None = None) -> None:
    """Write accumulated gaze counts to disk (batched), then reset the timer."""
    if st["current"] and not st["heat"].empty():
        update(st["current"], heatmap=st["heat"].take())
    st["last_flush"] = now if now is not None else time.time()


def handle(msg: dict, st: dict, link, now: float | None = None) -> None:
    """Handle one hub message. Separated from run() so it is testable without a
    socket. `link` only needs an .event(**kw) method; `now` lets tests control
    the flush clock."""
    now = now if now is not None else time.time()
    kind = msg.get("kind")
    if kind == "profile":
        op, name = msg.get("op"), msg.get("name") or st["current"]
        if not name:
            return
        if op == "login":
            _flush(st, now)                 # flush the previous user before switching
            st["current"], st["screen"] = name, ""
            p = read(name)
            created = p is None
            p = p or create(name)
            print(f"profiles: {'created' if created else 'read'} {name}")
            link.event(type="profile:loaded", **summary(p))
        elif op == "update":
            fields = {k: v for k, v in msg.items() if k not in ("kind", "op", "name")}
            update(name, **fields)
            print(f"profiles: updated {name} ({', '.join(fields)})")
        elif op == "delete":
            st["heat"].take()               # discard this profile's in-memory counts
            print(f"profiles: deleted {name}" if delete(name) else f"profiles: no profile for {name}")
            st["current"], st["screen"] = "", ""
    elif kind == "screen" and st["current"] and msg.get("id"):
        if msg["id"] != st["screen"]:
            _flush(st, now)                 # attribute prior counts before the screen changes
            st["screen"] = msg["id"]
        update(st["current"], screen=msg["id"], exercise=msg.get("exercise") or "")
    elif kind == "event" and st["current"]:
        ev = msg.get("event", {})
        etype = ev.get("type")
        if etype == "emotion":
            update(st["current"], mood=ev.get("label"))
        elif etype == "gaze":
            st["heat"].add(st["screen"], ev.get("cell"))
            if now - st["last_flush"] > FLUSH_EVERY:
                _flush(st, now)


def run() -> None:
    from link import Link

    link = Link("profiles")
    st = new_state()
    try:
        for msg in link.messages():
            handle(msg, st, link)
    finally:
        _flush(st)                          # never lose the last batch of counts


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        run()
    elif args[0] == "list":
        print("\n".join(all_names()) or "(no profiles)")
    elif args[0] == "show" and len(args) > 1:
        print(json.dumps(read(args[1]), indent=1))
    elif args[0] == "delete" and len(args) > 1:
        print("deleted" if delete(args[1]) else "not found")
    else:
        print(__doc__)
