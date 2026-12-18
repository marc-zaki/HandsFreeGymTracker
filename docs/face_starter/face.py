"""Face: face identification (Lab 6, face_recognition) and facial expression (Lab 6, DeepFace).

Identification (login screen 00): each frame's face is compared with the enrolled team photos in
engine/faces/<Name>.jpg. The app logs a person in only when Bluetooth and the face agree (both
are required by Phase IV); if they disagree it asks for a thumbs up.
  face:id {name, confidence}       name "unknown" when no enrolled face is close enough

Expression (every screen, about every 1.5 s): DeepFace's dominant emotion drives adaptive,
gym-related content in the app (motivation when sad or tired, a weight suggestion when happy, a
calmer screen with fewer corrections when angry).
  emotion {label, score}           sent when the label changes, or every 5 s

Enrol a team member (looks at the phone camera on the login screen):
    python engine/face.py --enrol Marc
Run:  python engine/face.py [--tolerance 0.5] [--show]
"""

import argparse
import time
from pathlib import Path

import cv2

FACES = Path(__file__).parent / "faces"
ID_SCREENS = {"00"}
ID_EVERY, EMOTION_EVERY, EMOTION_REPEAT = 0.8, 1.5, 5.0


def load_known():
    import face_recognition

    names, encs = [], []
    for f in sorted(list(FACES.glob("*.jpg")) + list(FACES.glob("*.jpeg")) + list(FACES.glob("*.png"))):
        found = face_recognition.face_encodings(face_recognition.load_image_file(str(f)))
        if found:
            names.append(f.stem)
            encs.append(found[0])
        else:
            print(f"face: no face found in {f.name}, skipped")
    print(f"face: enrolled {names}")
    return names, encs


def identify(rgb_small, names, encs, tolerance):
    """(name, confidence) of the largest face in the frame, or None if there is no face."""
    import face_recognition
    import numpy as np

    locs = face_recognition.face_locations(rgb_small)
    if not locs:
        return None
    big = max(locs, key=lambda l: (l[2] - l[0]) * (l[1] - l[3]))  # the person nearest the phone
    enc = face_recognition.face_encodings(rgb_small, [big])[0]
    if not encs:
        return "unknown", 0.0
    d = face_recognition.face_distance(encs, enc)
    i = int(np.argmin(d))
    return (names[i] if d[i] <= tolerance else "unknown"), round(float(1 - d[i]), 2)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tolerance", type=float, default=0.5, help="max face distance for a match (lower = stricter)")
    ap.add_argument("--enrol", default="", help="save the current camera face as engine/faces/<NAME>.jpg and exit")
    ap.add_argument("--show", action="store_true")
    ap.add_argument("--no-emotion", action="store_true")
    args = ap.parse_args()

    from part import FramePart

    part = FramePart("face")
    if args.enrol:
        FACES.mkdir(exist_ok=True)
        for img, _ in part.frames():
            out = FACES / f"{args.enrol}.jpg"
            cv2.imwrite(str(out), img)
            print(f"saved {out}; check that it shows one clear face")
            return

    names, encs = load_known()
    if not args.no_emotion:
        from deepface import DeepFace
    last_id = last_emo = 0.0
    last_label, last_label_at = "", 0.0

    for img, now in part.frames():
        if part.screen in ID_SCREENS and now - last_id > ID_EVERY:
            last_id = now
            small = cv2.cvtColor(cv2.resize(img, None, fx=0.5, fy=0.5), cv2.COLOR_BGR2RGB)
            who = identify(small, names, encs, args.tolerance)
            if who:
                part.link.event(type="face:id", name=who[0], confidence=who[1])
        if not args.no_emotion and part.screen and now - last_emo > EMOTION_EVERY:
            last_emo = now
            try:
                r = DeepFace.analyze(img, actions=["emotion"], enforce_detection=True, detector_backend="opencv", silent=True)
                r = r[0] if isinstance(r, list) else r
                label = r["dominant_emotion"]
                score = round(float(r["emotion"][label]) / 100, 2)
                if label != last_label or now - last_label_at > EMOTION_REPEAT:
                    part.link.event(type="emotion", label=label, score=score)
                    last_label, last_label_at = label, now
            except ValueError:
                pass  # no face in view (normal during a set at 2.5 m)
        if args.show:
            cv2.imshow("face", img), cv2.waitKey(1)


if __name__ == "__main__":
    main()
