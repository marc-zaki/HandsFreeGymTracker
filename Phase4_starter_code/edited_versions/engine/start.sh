#!/bin/sh
# Starts the whole engine: the hub (socket server) and every part. Ctrl+C stops all.
#   sh engine/start.sh                 everything
#   sh engine/start.sh --show          also open the pose window (camera + skeleton)
#   SKIP="gaze face" sh engine/start.sh    leave parts out (vision, face, gaze, bluetooth, profiles)
#   OBJECTS=bottle MODEL=yolo11n.pt sh engine/start.sh   what YOLO tracks (custom: MODEL=best.pt OBJECTS=dumbbell)
# The study logger runs in its own terminal:  python engine/study.py
PY="${PY:-$HOME/.conda/envs/HCI_Project/bin/python}"
cd "$(dirname "$0")"
PIDS=""
run() { case " $SKIP " in *" $1 "*) echo "skipping $1" ;; *) shift; "$PY" -u "$@" & PIDS="$PIDS $!" ;; esac }

"$PY" -u hub.py &
PIDS="$!"
sleep 1
run bluetooth bluetooth_id.py
run profiles profiles.py
run vision vision.py --model "${MODEL:-yolo11n.pt}" --objects "${OBJECTS:-bottle}"
run face face.py
run gaze gaze.py
trap 'kill $PIDS 2>/dev/null' EXIT INT TERM
"$PY" -u pose.py "$@"
