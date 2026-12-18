r"""
Integration tests for the gaze hub part (engine/gaze_part.py), runnable WITHOUT
a phone:

  1. HubClient wire protocol against a fake in-process TCP hub (fast, no MediaPipe):
     - sends the correct hello
     - sends the exact gaze event JSON
     - receives a forwarded frame
  2. GazeVision end-to-end on the real test_face.jpg (MediaPipe + pipeline),
     including the base64-JPEG decode path the hub uses. Skipped if MediaPipe,
     the model, or the test image is unavailable.

Run:
    .\.venv\Scripts\python.exe -m unittest tests.test_integration -v
"""

import os
import sys
import json
import base64
import socket
import threading
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ENGINE = os.path.join(ROOT, "engine")
if ENGINE not in sys.path:
    sys.path.insert(0, ENGINE)

import gaze_part
from gazelib import gaze_event_dict

MODEL = os.path.join(ENGINE, "models", "face_landmarker.task")
TEST_IMG = os.path.join(ROOT, "test_face.jpg")


def _recv_line(conn):
    buf = b""
    while b"\n" not in buf:
        chunk = conn.recv(4096)
        if not chunk:
            break
        buf += chunk
    line, _, _ = buf.partition(b"\n")
    return json.loads(line.decode())


class TestHubClientProtocol(unittest.TestCase):
    def setUp(self):
        self.server = socket.socket()
        self.server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server.bind(("127.0.0.1", 0))        # ephemeral port
        self.server.listen(1)
        self.port = self.server.getsockname()[1]
        self.accepted = {}

        def accept():
            conn, _ = self.server.accept()
            self.accepted["conn"] = conn
            self.accepted["hello"] = _recv_line(conn)
        self.t = threading.Thread(target=accept, daemon=True)
        self.t.start()

    def tearDown(self):
        try:
            self.accepted.get("conn").close()
        except Exception:
            pass
        self.server.close()

    def test_hello_event_and_frame(self):
        client = gaze_part.HubClient("gaze", host="127.0.0.1", port=self.port)
        self.t.join(timeout=2)
        conn = self.accepted["conn"]

        # 1. hello
        self.assertEqual(self.accepted["hello"], {"kind": "hello", "role": "gaze"})

        # 2. a gaze event -> exact wire shape
        client.event(**{"type": "gaze", "x": 0.421, "y": 0.55, "cell": 4})
        msg = _recv_line(conn)
        self.assertEqual(msg, {
            "kind": "event",
            "event": {"type": "gaze", "x": 0.421, "y": 0.55, "cell": 4},
        })

        # 3. a frame from the hub is received by the client
        conn.sendall((json.dumps({"kind": "frame", "t": 1, "jpg": "x"}) + "\n").encode())
        got = next(client.messages())
        self.assertEqual(got["kind"], "frame")
        self.assertEqual(got["jpg"], "x")

        client.sock.close()


@unittest.skipUnless(os.path.isfile(MODEL) and os.path.isfile(TEST_IMG),
                     "needs model + test_face.jpg")
class TestGazeVisionOnImage(unittest.TestCase):
    def test_end_to_end_emits_valid_event(self):
        try:
            import cv2
        except Exception as exc:
            self.skipTest("cv2 unavailable: " + repr(exc))

        from gazelib import GazeConfig
        cfg = GazeConfig(calib_min_samples=30)      # smaller for a quick test
        vision = gaze_part.GazeVision(cfg=cfg, continuous_calibration=True)
        try:
            bgr = cv2.imread(TEST_IMG)
            self.assertIsNotNone(bgr, "could not read test image")

            # Exercise the SAME base64-JPEG path the hub uses.
            ok, enc = cv2.imencode(".jpg", bgr)
            self.assertTrue(ok)
            jpg_b64 = base64.b64encode(enc.tobytes()).decode()

            last = None
            # Feed the frame repeatedly to let continuous calibration fill up.
            for _ in range(50):
                last = vision.process_jpeg_b64(jpg_b64)

            # A real face must have been detected (478-pt model).
            self.assertTrue(last["valid"], "expected a valid face result")
            self.assertTrue(last["calibrated"], "expected calibration to be ready")

            event = gaze_event_dict(last)
            self.assertIsNotNone(event, "expected a gaze event once calibrated")
            self.assertEqual(event["type"], "gaze")
            self.assertTrue(0.0 <= event["x"] <= 1.0)
            self.assertTrue(0.0 <= event["y"] <= 1.0)
            self.assertIn(event["cell"], range(12))
        finally:
            vision.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
