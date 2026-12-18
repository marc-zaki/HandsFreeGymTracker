#!/bin/sh
# Starts the engine: the hub (socket server), every part whose file exists, then pose tracking.
# Ctrl+C stops all.
#   sh engine/start.sh                     (add --show to see the camera and skeleton on the Mac)
#   SKIP="face gaze" sh engine/start.sh    leave parts out (names below), e.g. when one is not ready
PY="${PY:-$HOME/.conda/envs/HCI_Project/bin/python}"
cd "$(dirname "$0")"

PIDS=""
# start <name> <script>: runs the part unless SKIP lists it or its file is not in the repo yet.
start() {
  case " $SKIP " in *" $1 "*) echo "start.sh: skipping $1"; return ;; esac
  [ -f "$2" ] || return
  "$PY" -u "$2" &
  PIDS="$PIDS $!"
}

"$PY" -u hub.py &
PIDS="$!"
trap 'kill $PIDS 2>/dev/null' EXIT INT TERM
sleep 1

start bluetooth bluetooth_id.py   # login by phone
start profiles profiles.py        # Marc: profile CRUD + progress memory
# Weighted exercises need the bottle in view (pose.py); with no vision part there is nothing to see it.
case " $SKIP " in *" vision "*) export NEED_OBJECT="" ;; esac
[ -f vision.py ] || export NEED_OBJECT=""
export MODEL="${MODEL:-yolo11n.pt}"
export OBJECTS="${OBJECTS:-bottle}"
start vision vision.py            # Muhammad: YOLO objects + $1
start face face.py                # Shahd: face id + emotion
start gaze gaze.py                # Susanna: gaze heatmap
start voice voice.py              # speech recognition (Vosk): names, numbers, commands
# study.py is interactive: run it yourself in a second terminal (python engine/study.py).

"$PY" -u pose.py "$@"
