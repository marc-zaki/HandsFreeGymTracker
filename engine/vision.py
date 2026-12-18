"""Vision: YOLO object detection & tracking + object gestures + $1 object action recognition.

Default object choice:
  COCO's 80 classes (yolo11n.pt) have no dumbbell, so we default to `bottle` (a water bottle held
  like a dumbbell) as the honest fallback. Pass `--model best.pt --objects dumbbell` if using a
  custom-trained dumbbell model.

Hub role: `vision` (receives camera `frame`, `screen`, and `mode` messages from hub.py).

Sends (same contract as app/src/events.ts):
  object {label, x, y, w, h, id}         biggest tracked object, normalised 0..1 (~8/s)
  hand {x, y, shape: "object"}           moves the phone's cursor on near screens (~12/s)
  gesture {g, src: "object"}             quick raise + hold -> thumbsUp; sideways flick -> swipeL/R
  action {source: "object", move, score} $1 (DollarPy) classification of each still-to-still stroke

Record object $1 templates:
  ~/.conda/envs/HCI_Project/bin/python engine/vision.py --webcam --show --record curl

Run with the hub:
  ~/.conda/envs/HCI_Project/bin/python engine/vision.py --model yolo11n.pt --objects bottle --show

Run standalone with the laptop webcam (no hub needed):
  ~/.conda/envs/HCI_Project/bin/python engine/vision.py --webcam --show
"""

import argparse
import base64
import json
import math
import os
import threading
import time
from pathlib import Path

from dollarpy import Point, Recognizer, Template

NEAR_SCREENS = {"00", "01", "02", "06", "end"}
TEMPLATES_OBJ = Path(__file__).parent / "templates_obj"


class SafeRecognizer(Recognizer):
    """dollarpy's _resample mutates the list it is given (so stored templates grow on every call)
    and can come up a point short. Resample a copy and pad to exactly n points."""

    def _resample(self, points, n):
        copy = Template(points.name, list(points)) if isinstance(points, Template) else list(points)
        out = list(super()._resample(copy, n))
        while len(out) < n:
            out.append(Point(out[-1].x, out[-1].y, out[-1].stroke_id))
        return Template(points.name, out[:n]) if isinstance(points, Template) else out[:n]


class ObjectGestures:
    """Turns a tracked object's normalised centre (x, y in 0..1) into app gestures.

    No camera or YOLO inside so it can be unit-tested with synthetic paths:
      - quick raise + hold still -> "thumbsUp" (confirm)
      - quick sideways flick     -> "swipeL" / "swipeR" (front camera is unmirrored)
      - jitter and slow drift    -> ignored
    """

    STILL = 0.05          # max drift while holding still (fraction of frame, same as pose.py)
    HOLD_S = 0.5          # hold still for 0.5 s after raising to confirm
    RAISE_DY = 0.14       # minimum upward movement (negative y) to count as a raise
    RAISE_WINDOW_S = 0.6  # raise must happen within this window (slow drift will not trigger)
    RAISE_TIMEOUT_S = 1.5 # max time allowed to settle and hold after a raise starts
    SWIPE_DX = 0.20       # minimum sideways movement (fraction of frame)
    SWIPE_S = 0.5         # sideways flick must happen within this window
    COOLDOWN_S = 0.8      # minimum gap between consecutive gestures
    GAP_S = 0.4           # missing object longer than this resets the trail

    def __init__(self):
        self.trail: list[tuple[float, float, float]] = []  # (time, x, y)
        self.holding_raise = False
        self.raise_at = 0.0
        self.raise_peak_y = 1.0
        self.hold_since = 0.0
        self.hold_pts: list[tuple[float, float]] = []
        self.fired_at = float("-inf")
        self.last_seen = 0.0

    def _reset_hold(self) -> None:
        self.holding_raise = False
        self.hold_pts.clear()

    def update(self, pos: tuple[float, float] | None, now: float) -> str | None:
        if pos is None:
            if self.last_seen and now - self.last_seen > self.GAP_S:
                self.trail.clear()
                self._reset_hold()
            return None

        self.last_seen = now
        x, y = pos
        keep = max(self.RAISE_WINDOW_S, self.SWIPE_S)
        self.trail = [p for p in self.trail if now - p[0] <= keep] + [(now, x, y)]

        if now - self.fired_at < self.COOLDOWN_S:
            return None

        # 1. Sideways flick -> swipeL / swipeR (checked over the short SWIPE_S window)
        swin = [p for p in self.trail if now - p[0] <= self.SWIPE_S]
        if len(swin) >= 2:
            dx = swin[-1][1] - swin[0][1]
            dy = swin[-1][2] - swin[0][2]
            if abs(dx) > self.SWIPE_DX and abs(dx) > 1.5 * abs(dy):
                self.fired_at = now
                self.trail.clear()
                self._reset_hold()
                # Front camera is unmirrored: moving right in image (+x) is the user's left.
                return "swipeL" if dx > 0 else "swipeR"

        # 2. Quick raise + hold still -> thumbsUp (confirm)
        if not self.holding_raise:
            rwin = [p for p in self.trail if now - p[0] <= self.RAISE_WINDOW_S]
            if len(rwin) >= 2:
                dx = rwin[-1][1] - rwin[0][1]
                dy = rwin[-1][2] - rwin[0][2]  # image y grows downward, so up is negative
                if dy < -self.RAISE_DY and abs(dy) > 1.5 * abs(dx):
                    self.holding_raise = True
                    self.raise_at = now
                    self.raise_peak_y = y
                    self.hold_since = now
                    self.hold_pts = [(x, y)]
        else:
            self.raise_peak_y = min(self.raise_peak_y, y)
            if (y - self.raise_peak_y) > 0.08 or (now - self.raise_at > self.RAISE_TIMEOUT_S):
                self._reset_hold()
                return None
            self.hold_pts.append((x, y))
            xs = [p[0] for p in self.hold_pts]
            ys = [p[1] for p in self.hold_pts]
            drifted = (max(xs) - min(xs) >= self.STILL) or (max(ys) - min(ys) >= self.STILL)
            if drifted:
                # Still finishing the upward raise: restart the stillness timer from here.
                self.hold_since = now
                self.hold_pts = [(x, y)]
            elif now - self.hold_since >= self.HOLD_S:
                self.fired_at = now
                self.trail.clear()
                self._reset_hold()
                return "thumbsUp"

        return None


class ObjectActions:
    """Segments still-to-still object movements into single strokes and classifies them with $1
    (DollarPy) against templates saved in engine/templates_obj/<action>/.

    No camera or YOLO inside so it can be unit-tested with synthetic paths.
    """

    START_SPEED = 0.18   # frame-units/sec needed to start a stroke
    STOP_SPEED = 0.08    # frame-units/sec below which the object counts as still
    STILL_END_S = 0.35   # seconds of stillness to finish a stroke
    MIN_POINTS = 6       # minimum samples in a valid stroke
    MIN_PATH_LEN = 0.15  # minimum total distance travelled (ignores jitter)

    def __init__(self, templates_dir: Path | None = None):
        self.templates_dir = Path(templates_dir) if templates_dir else TEMPLATES_OBJ
        self.recognizer: SafeRecognizer | None = None
        self.prev: tuple[float, float] | None = None
        self.last_t: float = 0.0
        self.moving = False
        self.still_since: float | None = None
        self.stroke: list[list[float]] = []
        self.load()

    def load(self) -> None:
        templates = []
        if self.templates_dir.exists():
            for f in sorted(self.templates_dir.glob("*/*.json")):
                pts = json.loads(f.read_text())
                templates.append(Template(f.parent.name, [Point(x, y, 0) for x, y in pts]))
        self.recognizer = SafeRecognizer(templates) if templates else None

    def _path_length(self, stroke: list[list[float]]) -> float:
        return sum(
            math.hypot(b[0] - a[0], b[1] - a[1])
            for a, b in zip(stroke, stroke[1:])
        )

    def _finish_stroke(self) -> list[list[float]] | None:
        stroke = self.stroke
        self.moving = False
        self.still_since = None
        self.stroke = []
        if len(stroke) >= self.MIN_POINTS and self._path_length(stroke) >= self.MIN_PATH_LEN:
            return stroke
        return None

    def update(self, pos: tuple[float, float] | None, now: float) -> list[list[float]] | None:
        """Feed the object's (x, y) centre each frame. Returns a completed stroke when a
        still-to-still movement ends, otherwise None."""
        if pos is None:
            if self.moving and self.last_t and (now - self.last_t >= self.STILL_END_S):
                return self._finish_stroke()
            return None

        if self.prev is None:
            self.prev, self.last_t = pos, now
            return None

        dt = max(now - self.last_t, 1e-3)
        step = math.hypot(pos[0] - self.prev[0], pos[1] - self.prev[1])
        speed = step / dt
        prev_pos = self.prev
        self.prev, self.last_t = pos, now

        if not self.moving:
            if speed >= self.START_SPEED:
                self.moving = True
                self.still_since = None
                self.stroke = [[prev_pos[0], prev_pos[1]], [pos[0], pos[1]]]
            return None

        self.stroke.append([pos[0], pos[1]])
        if speed <= self.STOP_SPEED:
            self.still_since = self.still_since or now
            if now - self.still_since >= self.STILL_END_S:
                return self._finish_stroke()
        else:
            self.still_since = None
        return None

    def classify(self, stroke: list[list[float]]) -> tuple[str | None, float]:
        if not self.recognizer or len(stroke) < self.MIN_POINTS:
            return None, 0.0
        name, score = self.recognizer.recognize([Point(x, y, 0) for x, y in stroke])
        return name, round(float(score), 2)

    def save(self, action_name: str, stroke: list[list[float]]) -> Path:
        folder = self.templates_dir / action_name
        folder.mkdir(parents=True, exist_ok=True)
        n = len(list(folder.glob("*.json"))) + 1
        out = folder / f"{n:02d}.json"
        out.write_text(json.dumps([[round(x, 4), round(y, 4)] for x, y in stroke]))
        self.load()
        return out


def pick_biggest_box(boxes: list[dict]) -> dict | None:
    """When more than one matching object is in view (e.g. two bottles), pick the largest box
    by area (closest / held by the user)."""
    if not boxes:
        return None
    return max(boxes, key=lambda b: b["w"] * b["h"])


def resolve_class_ids(model_names: dict[int, str], wanted: list[str]) -> list[int] | None:
    """Map class names like ['bottle'] to YOLO integer class IDs."""
    by_lower = {name.lower(): idx for idx, name in model_names.items()}
    ids = []
    for name in wanted:
        key = name.strip().lower()
        if not key:
            continue
        if key in by_lower:
            ids.append(by_lower[key])
        else:
            print(f"vision: warning - class '{name}' not in model names")
    return ids or None


def main() -> None:
    ap = argparse.ArgumentParser(description="YOLO object tracking + $1 object action recognition")
    ap.add_argument("--model", default=os.environ.get("MODEL", "yolo11n.pt"), help="YOLO weights file")
    ap.add_argument("--objects", default=os.environ.get("OBJECTS", "bottle"), help="comma-separated class names to track")
    ap.add_argument("--conf", type=float, default=0.35, help="YOLO confidence threshold")
    ap.add_argument("--record", default=None, help="save each completed object stroke as a $1 template under this action name")
    ap.add_argument("--show", action="store_true", help="open a debug window showing detections and trail")
    ap.add_argument("--webcam", action="store_true", help="read from laptop webcam instead of hub.py (standalone testing)")
    args = ap.parse_args()

    # Lazy imports so selftest_vision.py runs without YOLO, OpenCV, or a camera.
    import cv2
    import numpy as np
    from ultralytics import YOLO

    model = YOLO(args.model)
    wanted = [s.strip() for s in args.objects.split(",") if s.strip()]
    class_ids = resolve_class_ids(model.names, wanted)
    print(f"vision: model={args.model}, objects={wanted} -> class_ids={class_ids}")

    gestures = ObjectGestures()
    actions = ObjectActions()

    state = {"screen": "00" if args.webcam else "", "technique": "both"}
    link = None
    cap = None
    latest: dict = {}
    cond = threading.Condition()

    if args.webcam:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("vision: could not open laptop webcam (index 0)")
        print("vision: running in standalone --webcam mode (no hub)")
    else:
        from link import Link

        link = Link("vision")

        def receive():
            for msg in link.messages():
                if msg["kind"] == "frame":
                    with cond:
                        latest["frame"] = msg
                        cond.notify()
                elif msg["kind"] == "screen":
                    state["screen"] = msg.get("id", "")
                elif msg["kind"] == "mode":
                    state["technique"] = msg.get("technique", "both")
                    print(f"vision: technique = {state['technique']}")

        threading.Thread(target=receive, daemon=True).start()

    def emit_event(**ev) -> None:
        if link is not None:
            link.event(**ev)
        elif ev.get("type") != "hand":
            print(f"[vision-webcam] {ev}")

    last_obj_at = 0.0
    last_hand_at = 0.0
    last_label_text = ""

    while True:
        if args.webcam:
            ok_frame, img = cap.read()
            if not ok_frame:
                break
        else:
            with cond:
                cond.wait_for(lambda: "frame" in latest)
                msg = latest.pop("frame")
            img = cv2.imdecode(np.frombuffer(base64.b64decode(msg["jpg"]), np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                continue

        now = time.time()
        h_img, w_img = img.shape[:2]

        # YOLO detection + persistent tracking (ByteTrack / BoT-SORT built into Ultralytics).
        results = model.track(img, persist=True, classes=class_ids, conf=args.conf, verbose=False)
        boxes = []
        if results and results[0].boxes is not None:
            for b in results[0].boxes:
                cx, cy, bw, bh = b.xywh[0].tolist()
                cls_id = int(b.cls[0].item())
                track_id = int(b.id[0].item()) if b.id is not None else -1
                boxes.append({
                    "label": str(model.names[cls_id]),
                    "x": round(cx / w_img, 3),
                    "y": round(cy / h_img, 3),
                    "w": round(bw / w_img, 3),
                    "h": round(bh / h_img, 3),
                    "id": track_id,
                })

        obj = pick_biggest_box(boxes)
        pos = (obj["x"], obj["y"]) if obj else None

        # 1. Send tracked object event (~8/s) for the app and Unity AR.
        if obj and now - last_obj_at >= 0.12:
            emit_event(type="object", **obj)
            last_obj_at = now

        # 2. Object as an input technique (disabled when study technique == "gesture").
        if state["technique"] != "gesture" and (args.webcam or state["screen"] in NEAR_SCREENS):
            if pos and now - last_hand_at >= 0.08:
                emit_event(type="hand", x=pos[0], y=pos[1], shape="object")
                last_hand_at = now
            fired = gestures.update(pos, now)
            if fired:
                emit_event(type="gesture", g=fired, src="object")
                last_label_text = f"gesture: {fired}"
                print(f"vision: {last_label_text}")

        # 3. $1 (DollarPy) action recognition on still-to-still object strokes.
        stroke = actions.update(pos, now)
        if stroke is not None:
            if args.record:
                saved = actions.save(args.record, stroke)
                last_label_text = f"recorded {args.record} ({len(stroke)} pts)"
                print(f"vision: saved template {saved} ({len(stroke)} pts)")
            else:
                move, score = actions.classify(stroke)
                if move is not None:
                    emit_event(type="action", source="object", move=move, score=score)
                    last_label_text = f"action: {move} ({score})"
                    print(f"vision: {last_label_text}")

        if args.show:
            if obj:
                x1 = int((obj["x"] - obj["w"] / 2) * w_img)
                y1 = int((obj["y"] - obj["h"] / 2) * h_img)
                x2 = int((obj["x"] + obj["w"] / 2) * w_img)
                y2 = int((obj["y"] + obj["h"] / 2) * h_img)
                cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 0), 2)
                cv2.putText(
                    img,
                    f"{obj['label']} #{obj['id']}",
                    (x1, max(20, y1 - 8)),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.7,
                    (0, 255, 0),
                    2,
                )
            for px, py in actions.stroke[-40:]:
                cv2.circle(img, (int(px * w_img), int(py * h_img)), 4, (0, 200, 255), -1)
            if last_label_text:
                cv2.putText(img, last_label_text, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 255, 0), 2)
            cv2.imshow("vision", img)
            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    if cap is not None:
        cap.release()
    if args.show:
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
