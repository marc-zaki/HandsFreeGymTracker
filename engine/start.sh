#!/bin/sh
# Starts the engine: the hub (socket server), Bluetooth login, then pose tracking. Ctrl+C stops all.
#   sh engine/start.sh            (add --show to see the camera and skeleton on the Mac)
PY="${PY:-$HOME/.conda/envs/HCI_Project/bin/python}"
cd "$(dirname "$0")"
"$PY" -u hub.py &
HUB=$!
sleep 1
"$PY" -u bluetooth_id.py &
BT=$!
trap 'kill $HUB $BT 2>/dev/null' EXIT INT TERM
"$PY" -u pose.py "$@"
