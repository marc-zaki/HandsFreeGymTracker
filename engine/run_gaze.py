r"""
Live gaze tracker (camera + MediaPipe) for the HCI project.

This is the ONLY module that needs the physical camera. It wires the live
feed into the pure-logic pipeline in engine/gaze/ and prints gaze events.

Controls (keys pressed in the video window):
    c = start calibration (look around all screen edges/corners for ~15 s)
    f = finish calibration
    r = reset calibration + smoothing
    q = quit (releases the camera, closes windows)

Robustness:
    - Camera opened with DirectShow (index 0).
    - Warm-up frames skipped; black/no-signal frames detected and reported.
    - Missing faces, read failures, and detection errors never crash the loop.
    - After many consecutive read failures it tries to REOPEN the camera
      instead of silently exiting.

Run (with the iPhone/Camo connected and streaming):
    .\.venv\Scripts\python.exe engine\run_gaze.py
"""

import os
import sys
import time
import json

# Make the sibling 'gaze' package importable when run as a script.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

MODEL_PATH = os.path.join(HERE, "models", "face_landmarker.task")
CAMERA_INDEX = 0
WARMUP_READS = 10
BLACK_THRESHOLD = 10.0
MAX_CONSEC_FAILS = 60          # ~a couple seconds before trying to reopen


def fail(message):
    print("\n[ERROR] " + message + "\n")
    sys.exit(1)


def open_camera(cv2):
    cap = cv2.VideoCapture(CAMERA_INDEX, cv2.CAP_DSHOW)
    if cap.isOpened():
        for _ in range(WARMUP_READS):
            cap.read()
    return cap


def main():
    if not os.path.isfile(MODEL_PATH):
        fail("Model not found: " + MODEL_PATH)

    try:
        import cv2
        import numpy as np
        import mediapipe as mp
        from mediapipe.tasks import python as mp_python
        from mediapipe.tasks.python import vision
        from gazelib import GazePipeline, GazeConfig, gaze_event_dict
        from gazelib.frame_utils import frame_brightness, is_black
    except Exception as exc:
        fail("Import failed: " + repr(exc))

    try:
        options = vision.FaceLandmarkerOptions(
            base_options=mp_python.BaseOptions(model_asset_path=MODEL_PATH),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1,
        )
        landmarker = vision.FaceLandmarker.create_from_options(options)
    except Exception as exc:
        fail("Failed to create FaceLandmarker: " + repr(exc))

    pipeline = GazePipeline(GazeConfig())

    cap = open_camera(cv2)
    if not cap.isOpened():
        landmarker.close()
        fail("Could not open camera index {} (DirectShow).".format(CAMERA_INDEX))

    window = "HCI Gaze Tracker - c:calibrate f:finish r:reset q:quit"
    frame_count = 0
    consec_fail = 0
    consec_black = 0
    start = time.time()
    last_event = None

    print("Running. Keys: c=calibrate  f=finish  r=reset  q=quit")

    try:
        while True:
            ok, frame = cap.read()

            # --- read failure handling (never silently exit) -------------
            if not ok or frame is None:
                consec_fail += 1
                if consec_fail >= MAX_CONSEC_FAILS:
                    print("Camera read failing; attempting to reopen...")
                    cap.release()
                    time.sleep(0.5)
                    cap = open_camera(cv2)
                    consec_fail = 0
                if cv2.waitKey(5) & 0xFF == ord('q'):
                    break
                continue
            consec_fail = 0

            frame_count += 1
            h, w = frame.shape[:2]
            brightness = frame_brightness(frame)

            # --- black / no-signal handling ------------------------------
            result = None
            if is_black(frame, BLACK_THRESHOLD):
                consec_black += 1
            else:
                consec_black = 0
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
                try:
                    det = landmarker.detect(mp_image)
                    landmarks = det.face_landmarks[0] if det.face_landmarks else None
                except Exception:
                    landmarks = None
                result = pipeline.process(landmarks)

            display = frame.copy()

            # --- draw landmarks + gaze cell ------------------------------
            if result and result["valid"] and result.get("x") is not None:
                # Emit the real Phase IV event as JSON (same contract as the hub).
                event = gaze_event_dict(result)
                if event and event != last_event:
                    print(json.dumps(event))
                    last_event = event

            # overlays
            elapsed = time.time() - start
            fps = frame_count / elapsed if elapsed > 0 else 0.0

            def put(text, y, color):
                cv2.putText(display, text, (12, y), cv2.FONT_HERSHEY_SIMPLEX,
                            0.6, color, 2, cv2.LINE_AA)

            put("FPS ~ {:.1f}   brightness {:.0f}".format(fps, brightness),
                28, (0, 255, 255))

            if consec_black >= 15:
                put("NO LIVE SIGNAL - is Camo streaming?", 54, (0, 0, 255))
            elif result is None:
                put("warming up...", 54, (200, 200, 200))
            else:
                if pipeline.calibrating:
                    pct = int(result["calib_progress"] * 100)
                    put("CALIBRATING {}%  (look around edges)".format(pct),
                        54, (0, 200, 255))
                elif not result["calibrated"]:
                    put("press 'c' to calibrate", 54, (0, 200, 255))

                if result["valid"] and result.get("cell") is not None:
                    put("cell {}   x={:.2f} y={:.2f}   eyes={}".format(
                        result["cell"], result["x"], result["y"],
                        result["used"]), 80, (0, 255, 0))
                    # draw grid + highlight current cell
                    cols, rows = pipeline.cfg.grid_cols, pipeline.cfg.grid_rows
                    for c in range(1, cols):
                        cv2.line(display, (w * c // cols, 0),
                                 (w * c // cols, h), (80, 80, 80), 1)
                    for rr in range(1, rows):
                        cv2.line(display, (0, h * rr // rows),
                                 (w, h * rr // rows), (80, 80, 80), 1)
                    cell = result["cell"]
                    cr, cc = cell // cols, cell % cols
                    cv2.rectangle(display,
                                  (w * cc // cols, h * cr // rows),
                                  (w * (cc + 1) // cols, h * (cr + 1) // rows),
                                  (0, 255, 0), 3)
                elif result["valid"]:
                    put("status: " + result["reason"], 80, (0, 200, 255))
                else:
                    put("status: " + result["reason"], 80, (0, 0, 255))

            cv2.imshow(window, display)

            # --- keys ----------------------------------------------------
            key = cv2.waitKey(1) & 0xFF
            if key == ord('q'):
                break
            elif key == ord('c'):
                pipeline.start_calibration()
                print("Calibration started. Look around all screen edges/corners.")
            elif key == ord('f'):
                pipeline.stop_calibration()
                print("Calibration finished. Calibrated:", pipeline.is_calibrated())
            elif key == ord('r'):
                pipeline.reset_calibration()
                print("Calibration reset.")
    finally:
        cap.release()
        cv2.destroyAllWindows()
        landmarker.close()

    print("Closed cleanly. Frames processed:", frame_count)


if __name__ == "__main__":
    main()
