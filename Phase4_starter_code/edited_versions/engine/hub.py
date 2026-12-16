"""Hub: the TCP socket server every part of the engine connects to (Lab 4: sockets + threads).

Parts connect, say who they are in their first message, then exchange newline-delimited JSON:

  bridge     the Vite dev server; sends camera frames and screen/profile updates from the phone, receives events
  pose       MediaPipe Pose + hand gestures + DollarPy (skeleton)          receives frames
  vision     YOLO object detection & tracking + DollarPy (objects)          receives frames
  face       face identification + facial expression (DeepFace)            receives frames
  gaze       MediaPipe Face Mesh iris → where on the screen the user looks  receives frames
  bluetooth  BLE device scanner (login)
  profiles   the user profile store (CRUD, progress, heatmaps)
  study      the experiment logger (Phase IV user study)
  unity      the AR app on the second laptop (mirrors the user)

Every event from any part goes to the phone and to every listener; screen updates and the study's
technique switch go to every part. JSON instead of the lab's pickle because the bridge is Node.
HOST 0.0.0.0 so the Unity laptop on the same Wi-Fi can connect.

Run:  ~/.conda/envs/HCI_Project/bin/python engine/hub.py
"""

import json
import socket
import threading

HOST, PORT = "0.0.0.0", 9000

FRAME_PARTS = ("pose", "vision", "face", "gaze")  # parts that need the camera
LISTENERS = ("unity", "profiles", "study")  # parts that need every event, as the phone does

clients: dict[str, socket.socket] = {}
last: dict[str, dict] = {}  # last screen and mode, replayed to parts that connect later
lock = threading.Lock()  # clients is shared between threads


def send(role: str, msg: dict) -> None:
    with lock:
        conn = clients.get(role)
    if conn:
        try:
            conn.sendall((json.dumps(msg) + "\n").encode())
        except OSError:
            pass


def to_all(msg: dict, but: str) -> None:
    with lock:
        roles = [r for r in clients if r != but]
    for r in roles:
        send(r, msg)


def route(role: str, msg: dict) -> None:
    kind = msg.get("kind")
    if kind == "frame":  # phone camera → every part that watches it
        for r in FRAME_PARTS:
            send(r, msg)
    elif kind == "event":  # any part → phone and listeners
        if msg["event"].get("type") not in ("hand", "gaze", "object"):  # ~10 a second each
            print(f"[{role}] {msg['event']}")
        send("bridge", msg)
        for r in LISTENERS:
            if r != role:
                send(r, msg)
    elif kind in ("screen", "mode"):  # phone screen, or the study's technique → every part
        last[kind] = msg
        to_all(msg, but=role)
    elif kind == "profile":  # phone → profile store (set results, height, weight, heatmap)
        send("profiles", msg)


def handle(conn: socket.socket, addr) -> None:
    role = "?"
    buf = b""
    try:
        while chunk := conn.recv(1 << 20):
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                msg = json.loads(line)
                if msg.get("kind") == "hello":
                    role = msg["role"]
                    with lock:
                        clients[role] = conn
                    print(f"{role} connected from {addr[0]}")
                    if role != "bridge":
                        for m in last.values():
                            send(role, m)
                    continue
                route(role, msg)
    except (OSError, json.JSONDecodeError) as e:
        print(f"{role}: {e}")
    finally:
        with lock:
            if clients.get(role) is conn:
                del clients[role]
        conn.close()
        print(f"{role} disconnected")


def wifi_ip() -> str:
    """This machine's address on the local network (what the Unity laptop types in)."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent; it only picks the outgoing interface
            return s.getsockname()[0]
    except OSError:
        return "see System Settings > Wi-Fi > Details"


def main() -> None:
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(10)
    print(f"hub listening on port {PORT} (Unity connects to this Mac's Wi-Fi IP: {wifi_ip()})")
    while True:
        conn, addr = server.accept()
        # One thread per part, so a slow part never blocks the others.
        threading.Thread(target=handle, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    main()
