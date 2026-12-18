r"""
Gaze hub part (Phase IV, Susanna) — integration adapter for Marc's engine.

Role in the hub: "gaze" (already listed in engine/hub.py CAMERA_PARTS). This
part CONSUMES the phone camera frames the hub forwards and SENDS gaze events.
It never opens a camera of its own, so it does not interfere with pose/hand
tracking or any other part.

Wire protocol (identical to Marc's engine/link.py):
  - connect TCP 127.0.0.1:9000, send {"kind":"hello","role":"gaze"}
  - receive newline-delimited JSON; frames are {"kind":"frame","t":..,"jpg": b64}
  - send events as {"kind":"event","event":{...}}

Event sent (exactly app/src/events.ts):
  {"type":"gaze","x":0.421,"y":0.55,"cell":4}   x,y in 0..1; cell = row*3+col (3x4)

Calibration: this headless part has no keyboard, so it self-calibrates
CONTINUOUSLY (the P5/P95 rolling window keeps adapting to the user's observed
eye-movement range). No absolute screen calibration is implied.

DROP-IN FOR MARC'S ENGINE:
  - copy the gazelib/ package AND this file (renamed to gaze.py) into engine/;
    start.sh already has `start gaze gaze.py`.
  - the built-in HubClient below is protocol-identical to link.Link; if you
    prefer, delete it and use  `from link import Link as HubClient`.

Run standalone in THIS project (needs a hub + frames; see the fake-hub test):
  .\.venv\Scripts\python.exe engine\gaze_part.py
"""

import os
import sys
import json
import time
import base64
import socket
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MODEL_PATH = os.path.join(HERE, "models", "face_landmarker.task")
HUB_HOST, HUB_PORT = "127.0.0.1", 9000      # same as engine/hub.py
ROLE = "gaze"


# --------------------------------------------------------------------------
# Minimal hub client — byte-for-byte the same protocol as engine/link.py.
# --------------------------------------------------------------------------
class HubClient:
    def __init__(self, role, host=HUB_HOST, port=HUB_PORT):
        self.role = role
        self.host = host
        self.port = port
        self.sock = self._connect()
        self.buf = b""

    def _connect(self):
        while True:
            try:
                s = socket.create_connection((self.host, self.port))
                s.sendall((json.dumps({"kind": "hello", "role": self.role}) + "\n").encode())
                print(f"{self.role}: connected to hub")
                return s
            except OSError:
                print(f"{self.role}: hub not running, retrying…")
                time.sleep(1)

    def send(self, msg):
        self.sock.sendall((json.dumps(msg) + "\n").encode())

    def event(self, **event):
        self.send({"kind": "event", "event": event})

    def messages(self):
        while chunk := self.sock.recv(1 << 20):
            self.buf += chunk
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                yield json.loads(line)


# --------------------------------------------------------------------------
# Vision: decode a frame, run MediaPipe + the gaze pipeline, return a result.
# Importable and testable WITHOUT a hub or a phone.
# --------------------------------------------------------------------------
class GazeVision:
    def __init__(self, model_path=MODEL_PATH, cfg=None, continuous_calibration=True):
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        from gazelib import GazePipeline, GazeConfig

        self._mp = mp
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=model_path),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
        )
        self.landmarker = vision.FaceLandmarker.create_from_options(options)
        self.pipeline = GazePipeline(cfg or GazeConfig())
        if continuous_calibration:
            self.pipeline.start_calibration()

    def process_bgr(self, bgr):
        """Run detection + pipeline on a BGR image. Returns a result dict."""
        if bgr is None:
            return self.pipeline.process(None)
        import cv2
        rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
        mp_image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        try:
            det = self.landmarker.detect(mp_image)
            landmarks = det.face_landmarks[0] if det.face_landmarks else None
        except Exception:
            landmarks = None
        return self.pipeline.process(landmarks)

    def process_jpeg_b64(self, jpg_b64):
        """Decode a base64 JPEG (the hub 'jpg' field) and process it."""
        import cv2
        import numpy as np
        img = cv2.imdecode(np.frombuffer(base64.b64decode(jpg_b64), np.uint8),
                           cv2.IMREAD_COLOR)
        return self.process_bgr(img)

    def close(self):
        try:
            self.landmarker.close()
        except Exception:
            pass


# --------------------------------------------------------------------------
# Main: hub part loop.
# --------------------------------------------------------------------------
def main():
    from gazelib import gaze_event_dict

    if not os.path.isfile(MODEL_PATH):
        print("[ERROR] Model not found:", MODEL_PATH)
        sys.exit(1)

    vision = GazeVision()
    hub = HubClient(ROLE)

    latest = {}
    state = {"screen": ""}
    cond = threading.Condition()

    def receive():
        for msg in hub.messages():
            kind = msg.get("kind")
            if kind == "frame":
                with cond:
                    latest["frame"] = msg      # newest only; old frames dropped
                    cond.notify()
            elif kind == "screen":
                state["screen"] = msg.get("id", "")
            # other kinds (mode, etc.) are ignored safely

    threading.Thread(target=receive, daemon=True).start()
    print("gaze: running (continuous self-calibration). Waiting for frames…")

    last_event = None
    frames = 0
    fps_t = time.time()

    while True:
        with cond:
            cond.wait_for(lambda: "frame" in latest)
            msg = latest.pop("frame")

        try:
            result = vision.process_jpeg_b64(msg["jpg"])
        except Exception as exc:
            # A single bad frame must never kill the part.
            print("gaze: frame error:", repr(exc))
            continue

        frames += 1
        # Emission policy: ONE sample per processed frame (~12/s) while calibrated,
        # NOT only when the value changes. The profiles heatmap counts "where the
        # user looked" over time, so counts must be proportional to dwell: a steady
        # stare at one cell must accumulate, not register once. (See integration/
        # README_gaze_heatmap.md for the full trade-off.)
        event = gaze_event_dict(result)
        if event:
            hub.event(**event)             # -> {"kind":"event","event":{...}}
            last_event = event

        now = time.time()
        if now - fps_t > 5:
            prog = result.get("calib_progress", 0.0) if result else 0.0
            cal = result.get("calibrated", False) if result else False
            print(f"gaze: {frames / (now - fps_t):.1f} fps, "
                  f"calibrated={cal} progress={prog:.0%}, screen={state['screen']}")
            frames, fps_t = 0, now


if __name__ == "__main__":
    main()
