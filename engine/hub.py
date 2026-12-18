"""Hub: the TCP socket server every part of the engine connects to (Lab 4: sockets + threads).

Parts connect, say who they are in their first message, then exchange newline-delimited JSON:

  bridge     the Vite dev server; sends camera frames + screen + profile messages from the phone,
             receives events for it
  pose       MediaPipe + DollarPy; camera part, sends events (distance, reps, faults...)
  vision     YOLO object input; camera part
  face       face identification + facial expression; camera part
  gaze       gaze heatmap; camera part
  voice      speech recognition (Vosk); sends voice events, receives the phone's `mute`
  bluetooth  device scanner; sends login events
  profiles   one JSON profile per person (CRUD); listener
  study      operator tool for the experiment; listener, sends `mode`
  unity      the AR scene on the other laptop; listener

JSON instead of the lab's pickle because the bridge is Node, not Python.
Run:  ~/.conda/envs/HCI_Project/bin/python engine/hub.py
"""

import json
import socket
import threading

HOST, PORT = "127.0.0.1", 9000  # where parts on THIS Mac connect
BIND = "0.0.0.0"  # where the hub listens: the Unity laptop on the same Wi-Fi must reach it

CAMERA_PARTS = ("pose", "vision", "face", "gaze")  # receive every camera frame
EVENT_LISTENERS = ("bridge", "unity", "profiles", "study")  # receive every event

clients: dict[str, socket.socket] = {}
last: dict[str, dict] = {}  # last `screen` and `mode` message, replayed to parts that connect later
lock = threading.Lock()  # clients and last are shared between threads


def wifi_ip() -> str:
    """The Mac's address on the Wi-Fi, for the Unity laptop. UDP connect sends nothing; it only
    makes the OS pick the outgoing interface."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def send(role: str, msg: dict) -> None:
    with lock:
        conn = clients.get(role)
    if conn:
        try:
            conn.sendall((json.dumps(msg) + "\n").encode())
        except OSError:
            pass  # that part is gone; its own thread removes it


def everyone_but(role: str) -> list[str]:
    with lock:
        return [r for r in clients if r != role]


def route(role: str, msg: dict) -> None:
    kind = msg.get("kind")
    if kind == "frame":  # phone camera → every camera part
        for r in CAMERA_PARTS:
            send(r, msg)
    elif kind == "event":  # a part → the phone and the listeners (never back to the sender)
        if msg["event"].get("type") != "hand":  # the hand cursor is ~12 messages a second
            print(f"[{role}] {msg['event']}")
        for r in EVENT_LISTENERS:
            if r != role:
                send(r, msg)
        if msg["event"].get("type") == "object":  # pose only needs to know a bottle is in view
            send("pose", msg)
    elif kind in ("screen", "mode"):  # → every part, and remembered for late joiners
        with lock:
            last[kind] = msg
        for r in everyone_but(role):
            send(r, msg)
    elif kind == "profile":  # phone → the profiles part only
        send("profiles", msg)
    elif kind == "mute":  # phone speaking → the voice part, so it does not hear the app
        send("voice", msg)


def handle(conn: socket.socket, addr) -> None:
    role = "?"
    buf = b""
    try:
        while chunk := conn.recv(65536):
            buf += chunk
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                msg = json.loads(line)
                if msg.get("kind") == "hello":
                    role = msg["role"]
                    with lock:
                        clients[role] = conn
                        replay = list(last.values())
                    print(f"{role} connected from {addr[0]}")
                    if role != "bridge":
                        for m in replay:
                            send(role, m)
                    continue
                route(role, msg)
    except (OSError, json.JSONDecodeError, KeyError) as e:
        print(f"{role}: {e}")
    finally:
        with lock:
            if clients.get(role) is conn:
                del clients[role]
        conn.close()
        print(f"{role} disconnected")


def make_server(port: int = PORT) -> socket.socket:
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((BIND, port))
    server.listen(10)
    return server


def serve(server: socket.socket) -> None:
    while True:
        conn, addr = server.accept()
        # One thread per part, so a slow part never blocks the others.
        threading.Thread(target=handle, args=(conn, addr), daemon=True).start()


def main() -> None:
    server = make_server()
    print(f"hub listening on {BIND}:{PORT}")
    print(f"Unity laptop: connect to {wifi_ip()}:{PORT}")
    serve(server)


if __name__ == "__main__":
    main()
