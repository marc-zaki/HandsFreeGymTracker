"""Face: face identification (Lab 6, face_recognition) and facial expression (Lab 6, DeepFace).

Hub role: `face` (receives camera `frame` and `screen` messages from hub.py).
Uses Link("face") directly (like vision.py) and keeps only the newest frame so slow models
never build up a queue.

Identification (login screen 00, every ~0.8 s):
  Compares the largest face in view against enrolled photos in engine/faces/<Name>.jpg
  (file stem must match "<Name>'s iPhone" from bluetooth_id.py).
  Sends: face:id {name, confidence}   (name is "unknown" if best distance > tolerance)

Facial expression (near screens only, every ~1.5 s):
  Runs DeepFace emotion analysis (7 classes). Handles "no face found" quietly.
  Sends: emotion {label, score}       (when the label changes, or every 5 s)

Enrol a team member from the next camera frame:
  python engine/face.py --enrol Shahd
  python engine/face.py --webcam --enrol Shahd   (with laptop webcam, no hub)
Run with the hub:
  python engine/face.py [--tolerance 0.5] [--show] [--no-emotion]
Run standalone with laptop webcam:
  python engine/face.py --webcam --show
"""

import argparse
import base64
import math
import threading
import time
from pathlib import Path

FACES = Path(__file__).parent / "faces"
ID_SCREENS = {"00"}
NEAR_SCREENS = {"00", "01", "02", "06", "end"}
ID_EVERY = 0.8
EMOTION_EVERY = 1.5
EMOTION_REPEAT = 5.0


def box_area(loc: tuple[int, int, int, int]) -> int:
    """Area of a face_recognition (top, right, bottom, left) bounding box."""
    top, right, bottom, left = loc
    return max(0, bottom - top) * max(0, right - left)


def pick_biggest_face(locs: list[tuple[int, int, int, int]]) -> tuple[int, int, int, int] | None:
    """Return the largest face box (closest person to the camera), or None if empty."""
    if not locs:
        return None
    return max(locs, key=box_area)


def face_distances(known_encodings: list, candidate_encoding) -> list[float]:
    """Euclidean (L2) distance between 128-d face encodings.

    Uses face_recognition.face_distance when installed, and falls back to pure-Python
    math.dist so unit tests can run without dlib/face_recognition.
    """
    try:
        import face_recognition

        return [float(d) for d in face_recognition.face_distance(known_encodings, candidate_encoding)]
    except ImportError:
        return [math.dist(candidate_encoding, k) for k in known_encodings]


def match_encoding(
    encoding,
    names: list[str],
    known_encodings: list,
    tolerance: float = 0.5,
) -> tuple[str, float]:
    """Match one 128-d face encoding against enrolled team encodings.

    Returns (name, confidence) where name is "unknown" if the smallest distance exceeds
    tolerance (or if no team photos are enrolled).
    """
    if not known_encodings or not names:
        return ("unknown", 0.0)
    dists = face_distances(known_encodings, encoding)
    best_i = min(range(len(dists)), key=lambda i: dists[i])
    best_dist = dists[best_i]
    confidence = round(max(0.0, 1.0 - best_dist), 2)
    if best_dist <= tolerance:
        return (names[best_i], confidence)
    return ("unknown", confidence)


def load_known(faces_dir: Path = FACES) -> tuple[list[str], list]:
    """Load one 128-d encoding per enrolled photo in engine/faces/<Name>.jpg."""
    import face_recognition

    names: list[str] = []
    encs: list = []
    if not faces_dir.exists():
        print(f"face: no {faces_dir} folder yet (use --enrol <Name> to add team photos)")
        return names, encs

    files = sorted(list(faces_dir.glob("*.jpg")) + list(faces_dir.glob("*.jpeg")) + list(faces_dir.glob("*.png")))
    for f in files:
        img = face_recognition.load_image_file(str(f))
        found = face_recognition.face_encodings(img)
        if found:
            names.append(f.stem)
            encs.append(found[0])
        else:
            print(f"face: no face found in {f.name}, skipped")
    print(f"face: enrolled {names}")
    return names, encs


def identify(
    rgb_small,
    names: list[str],
    known_encodings: list,
    tolerance: float = 0.5,
) -> tuple[str, float, tuple[int, int, int, int]] | None:
    """Detect faces in an RGB frame, pick the biggest face, and match it."""
    import face_recognition

    locs = face_recognition.face_locations(rgb_small)
    big = pick_biggest_face(locs)
    if big is None:
        return None
    encs = face_recognition.face_encodings(rgb_small, [big])
    if not encs:
        return None
    name, conf = match_encoding(encs[0], names, known_encodings, tolerance)
    return (name, conf, big)


def analyze_emotion(img) -> tuple[str, float] | None:
    """Run DeepFace emotion analysis on a BGR frame; return (label, score) or None."""
    from deepface import DeepFace

    try:
        res = DeepFace.analyze(
            img,
            actions=["emotion"],
            enforce_detection=True,
            detector_backend="opencv",
            silent=True,
        )
    except ValueError:
        # DeepFace raises ValueError when no face is detected (normal when stepping away).
        return None
    if isinstance(res, list):
        if not res:
            return None
        res = res[0]
    label = str(res["dominant_emotion"])
    score = round(float(res["emotion"][label]) / 100.0, 2)
    return (label, score)


def main() -> None:
    ap = argparse.ArgumentParser(description="Face identification and emotion monitoring part")
    ap.add_argument("--tolerance", type=float, default=0.5, help="max face distance for a match (lower = stricter)")
    ap.add_argument("--enrol", default="", help="save the next camera frame as engine/faces/<Name>.jpg and exit")
    ap.add_argument("--show", action="store_true", help="show a debug preview window")
    ap.add_argument("--no-emotion", action="store_true", help="disable DeepFace emotion analysis")
    ap.add_argument("--webcam", action="store_true", help="use laptop webcam directly (standalone test, no hub)")
    args = ap.parse_args()

    import cv2
    import numpy as np

    link = None
    cap = None
    latest: dict = {}
    cond = threading.Condition()
    state = {"screen": "00" if args.webcam else ""}

    if args.webcam:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise RuntimeError("face: could not open laptop webcam (index 0)")
        print("face: running in standalone --webcam mode (no hub)")
    else:
        from link import Link

        link = Link("face")

        def receive() -> None:
            for msg in link.messages():
                kind = msg.get("kind")
                if kind == "frame":
                    # Overwrite any unprocessed frame so we always inspect the freshest camera image.
                    with cond:
                        latest["frame"] = msg
                        cond.notify()
                elif kind == "screen":
                    state["screen"] = msg.get("id", "")

        threading.Thread(target=receive, daemon=True).start()

    def next_frame():
        if args.webcam:
            ok_frame, frame = cap.read()
            return frame if ok_frame else None
        with cond:
            cond.wait_for(lambda: "frame" in latest)
            msg = latest.pop("frame")
        return cv2.imdecode(np.frombuffer(base64.b64decode(msg["jpg"]), np.uint8), cv2.IMREAD_COLOR)

    def emit_event(**ev) -> None:
        if link is not None:
            link.event(**ev)
        else:
            print(f"[face-webcam] {ev}")

    try:
        if args.enrol:
            FACES.mkdir(exist_ok=True)
            while True:
                img = next_frame()
                if img is None:
                    if args.webcam:
                        print("face: webcam ended before capturing a frame")
                        return
                    continue
                out = FACES / f"{args.enrol}.jpg"
                cv2.imwrite(str(out), img)
                print(f"face: saved {out}; check that it shows one clear face")
                return

        names, encs = load_known()
        last_id = 0.0
        last_emo = 0.0
        last_label = ""
        last_label_at = 0.0
        last_box = None
        last_face_text = ""
        last_emo_text = ""

        while True:
            img = next_frame()
            if img is None:
                if args.webcam:
                    break
                continue

            now = time.time()
            screen = state["screen"]

            # 1. Face identification on login screen (00), every ~0.8 s.
            if (args.webcam or screen in ID_SCREENS) and now - last_id >= ID_EVERY:
                last_id = now
                small = cv2.cvtColor(cv2.resize(img, None, fx=0.5, fy=0.5), cv2.COLOR_BGR2RGB)
                who = identify(small, names, encs, args.tolerance)
                if who:
                    name, conf, box = who
                    last_box = tuple(v * 2 for v in box)
                    last_face_text = f"{name} ({conf:.2f})"
                    emit_event(type="face:id", name=name, confidence=conf)

            # 2. Emotion analysis on near screens only, every ~1.5 s.
            if not args.no_emotion and (args.webcam or screen in NEAR_SCREENS) and now - last_emo >= EMOTION_EVERY:
                last_emo = now
                emo = analyze_emotion(img)
                if emo:
                    label, score = emo
                    last_emo_text = f"{label} ({score:.2f})"
                    if label != last_label or now - last_label_at >= EMOTION_REPEAT:
                        emit_event(type="emotion", label=label, score=score)
                        last_label = label
                        last_label_at = now

            if args.show:
                vis = img.copy()
                if last_box is not None:
                    top, right, bottom, left = last_box
                    color = (0, 200, 0) if not last_face_text.startswith("unknown") else (0, 180, 255)
                    cv2.rectangle(vis, (left, top), (right, bottom), color, 2)
                    cv2.putText(vis, last_face_text, (left, max(24, top - 10)), cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
                if last_emo_text:
                    cv2.putText(vis, last_emo_text, (16, 36), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (255, 220, 0), 2)
                cv2.imshow("face", vis)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
    finally:
        if cap is not None:
            cap.release()
        if args.show:
            cv2.destroyAllWindows()


if __name__ == "__main__":
    main()
