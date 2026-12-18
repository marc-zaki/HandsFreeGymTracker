r"""
Deployment entry point for the Phase IV gaze part (Susanna) in Marc's engine.

Marc's engine/hub.py lists role "gaze" in CAMERA_PARTS, and engine/start.sh
launches this file by name:  `start gaze gaze.py  # Susanna: gaze heatmap`.

This is the HUB-CONNECTED implementation: it connects to the socket hub as role
"gaze", consumes the phone camera frames the hub forwards, runs MediaPipe Face
Landmarker + the gaze pipeline (gazelib), and sends
    {"type":"gaze","x":..,"y":..,"cell":..}
events back through the hub. It does NOT open a camera of its own, so it never
interferes with pose/hand tracking.

It is a thin entry point over engine/gaze_part.py (the implementation module),
so there is a single source of truth. This is NOT engine/run_gaze.py, which is
the standalone webcam debug runner and is not used in the integrated system.

Requires (alongside this file, in engine/):
    gaze_part.py                 the implementation (HubClient, GazeVision, main)
    gazelib/                     the gaze logic package
    models/face_landmarker.task  the MediaPipe model (see the delivery README)

Run (started automatically by start.sh, or manually against a running hub):
    python engine/gaze.py
"""

import os
import sys

# Ensure this directory is importable when run as a script from anywhere.
HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

from gaze_part import main  # the hub-connected gaze part

if __name__ == "__main__":
    main()
