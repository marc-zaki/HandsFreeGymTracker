"""Vision: YOLO object detection & tracking (Lab 8) and $1 action recognition on the object (Lab 5).

The tracked object (a dumbbell with a custom model, or a stand-in COCO class such as a bottle) is
the second interaction technique of the Phase IV study, next to MediaPipe hand gestures:
  - its position moves the same on-screen cursor the hand moves (hand {x, y, shape: "object"}),
    so every ◀ ▶ box and the exercise card can be pointed at with the object;
  - raising it quickly (up by RAISE of the frame within a second, then holding) is a confirm,
    sent as gesture thumbsUp, exactly like a thumbs up;
  - moving it sideways quickly browses (swipeL / swipeR).
Each movement of the object, from still to still, is one stroke; DollarPy classifies it against
recorded templates (engine/templates_obj/<name>/) and sends action {source: "object", move, score}.

Sends:   object {label, x, y, w, h, id}   ~8 a second (also mirrored by the AR app)
         hand {x, y, shape: "object"}     near screens, unless the study switched to "gesture"
         gesture {g, src: "object"}        raise -> thumbsUp, sideways -> swipeL / swipeR
         action {source: "object", move, score}

COCO (yolo11n.pt) has no dumbbell. Either train one (Roboflow export, Lab 8) and pass --model best.pt
--objects dumbbell, or use a stand-in:  --objects bottle  (the default).

Run:     python engine/vision.py [--model yolo11n.pt] [--objects bottle] [--show] [--record curl]
"""

import argparse
import json
import math
import time
from pathlib import Path

TEMPLATES = Path(__file__).parent / "templates_obj"
NEAR_SCREENS = {"00", "01", "02", "06", "end"}


class ObjectInput:
    """Turns the tracked object's centre (0..1 in the frame) into gestures and strokes. No camera
    or YOLO in here, so it can be tested on its own (engine/selftest_phase4.py)."""

    RAISE = 0.18  # how far up (fraction of the frame height) counts as a raise
    SIDE = 0.22  # how far sideways counts as a swipe
    WINDOW = 1.0  # ...within this many seconds
    HOLD = 0.3  # a raise must end with the object held this still for this long
    STILL = 0.02  # per-frame movement below this is "still"
    REFRACTORY = 1.2  # no new gesture this soon after one
    MIN_STROKE = 0.12  # a stroke shorter than this (path length) is jitter, not an action

    def __init__(self):
        self.trail: list[tuple[float, float, float]] = []
        self.fired_at = -1e9
        self.stroke: list[tuple[float, float]] = []
        self.still_since: float | None = None
        self.prev: tuple[float, float] | None = None

    def update(self, t: float, x: float, y: float) -> tuple[str | None, list[tuple[float, float]] | None]:
        """Returns (gesture or None, finished stroke or None)."""
        self.trail = [p for p in self.trail if t - p[0] <= self.WINDOW] + [(t, x, y)]
        moved = math.dist(self.prev, (x, y)) if self.prev else 0.0
        self.prev = (x, y)
        gesture = None
        if moved < self.STILL:
            self.still_since = self.still_since if self.still_since is not None else t
        else:
            self.still_since = None
        if t - self.fired_at > self.REFRACTORY and len(self.trail) > 2:
            y0 = max(p[2] for p in self.trail)  # lowest point in the window (image y grows down)
            dx = self.trail[-1][1] - self.trail[0][1]
            held = self.still_since is not None and t - self.still_since >= self.HOLD
            if y0 - y > self.RAISE and held:
                gesture = "thumbsUp"
            elif abs(dx) > self.SIDE and abs(dx) > 2 * abs(self.trail[-1][2] - self.trail[0][2]):
                gesture = "swipeL" if dx > 0 else "swipeR"  # front camera: unmirrored, as in pose.py
            if gesture:
                self.fired_at, self.trail = t, [(t, x, y)]
        # strokes: still -> moving -> still
        stroke = None
        if self.still_since is None:
            self.stroke.append((x, y))
        elif len(self.stroke) > 3:
            length = sum(math.dist(a, b) for a, b in zip(self.stroke, self.stroke[1:]))
            if length >= self.MIN_STROKE:
                stroke = self.stroke
            self.stroke = []
        else:
            self.stroke = []
        return gesture, stroke


class ObjectMoves:
    """$1-style recognition (DollarPy) of object strokes, with templates recorded per action."""

    def __init__(self):
        from dollarpy import Point, Recognizer, Template

        self.Point, self.Recognizer, self.Template = Point, Recognizer, Template
        self.load()

    def load(self):
        temps = [self.Template(f.parent.name, [self.Point(x, y, 1) for x, y in json.loads(f.read_text())]) for f in sorted(TEMPLATES.glob("*/*.json"))]
        self.rec = self.Recognizer(temps) if temps else None
        print(f"object templates: { {d.name: len(list(d.glob('*.json'))) for d in TEMPLATES.glob('*') if d.is_dir()} }")

    def classify(self, stroke):
        if not self.rec or len(stroke) < 6:
            return None, 0.0
        name, score = self.rec.recognize([self.Point(x, y, 1) for x, y in stroke])
        return name, round(float(score), 2)

    def save(self, name: str, stroke) -> None:
        d = TEMPLATES / name
        d.mkdir(parents=True, exist_ok=True)
        n = len(list(d.glob("*.json"))) + 1
        (d / f"{n:02d}.json").write_text(json.dumps([[round(x, 4), round(y, 4)] for x, y in stroke]))
        print(f"saved object template {name} #{n}")
        self.load()


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="yolo11n.pt", help="YOLO weights (custom dumbbell model: best.pt)")
    ap.add_argument("--objects", default="bottle", help="comma-separated class names to track")
    ap.add_argument("--conf", type=float, default=0.35)
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--record", default="", help="save every object stroke as a template with this name")
    args = ap.parse_args()

    import cv2
    from ultralytics import YOLO

    from part import FramePart

    part = FramePart("vision")
    model = YOLO(args.model)
    wanted = {n.strip() for n in args.objects.split(",")}
    ids = [i for i, n in model.names.items() if n in wanted]
    if not ids:
        raise SystemExit(f"none of {wanted} in this model; it has: {sorted(model.names.values())[:20]}…")
    print(f"vision: tracking {[model.names[i] for i in ids]} with {args.model}")
    inp, moves = ObjectInput(), ObjectMoves()
    last_sent, frames, fps_t = 0.0, 0, time.time()

    for img, now in part.frames():
        res = model.track(img, persist=True, classes=ids, conf=args.conf, verbose=False, imgsz=480)[0]
        frames += 1
        if now - fps_t > 5:
            print(f"vision: {frames / (now - fps_t):.1f} fps, screen {part.screen}, technique {part.technique}")
            frames, fps_t = 0, now
        if res.boxes is None or len(res.boxes) == 0:
            if args.show:
                cv2.imshow("vision", img), cv2.waitKey(1)
            continue
        # The biggest box of the wanted classes is the user's object (others are in the background).
        H, W = img.shape[:2]
        k = int(max(range(len(res.boxes)), key=lambda i: float(res.boxes.xywh[i][2] * res.boxes.xywh[i][3])))
        cx, cy, bw, bh = (float(v) for v in res.boxes.xywh[k])
        x, y = cx / W, cy / H
        tid = int(res.boxes.id[k]) if res.boxes.id is not None else -1
        label = model.names[int(res.boxes.cls[k])]
        if now - last_sent > 0.12:
            part.link.event(type="object", label=label, x=round(x, 3), y=round(y, 3), w=round(bw / W, 3), h=round(bh / H, 3), id=tid)
            last_sent = now
        gesture, stroke = inp.update(now, x, y)
        object_input = part.technique != "gesture" and part.screen in NEAR_SCREENS
        if object_input:
            part.link.event(type="hand", x=round(x, 3), y=round(y, 3), shape="object")
            if gesture:
                part.link.event(type="gesture", g=gesture, src="object")
        if stroke:
            if args.record:
                moves.save(args.record, stroke)
            else:
                move, score = moves.classify(stroke)
                if move:
                    part.link.event(type="action", source="object", move=move, score=score)
        if args.show:
            cv2.imshow("vision", res.plot()), cv2.waitKey(1)


if __name__ == "__main__":
    main()
