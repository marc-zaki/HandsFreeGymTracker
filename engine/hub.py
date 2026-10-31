"""Hub: the TCP socket server every part of the engine connects to (Lab 4: sockets + threads).

Parts connect, say who they are in their first message, then exchange newline-delimited JSON:

  bridge     the Vite dev server; sends camera frames from the phone, receives events for it
  pose       MediaPipe + DollarPy; receives frames, sends events (distance, reps, faults...)
  bluetooth  device scanner; sends login events

JSON instead of the lab's pickle because the bridge is Node, not Python.
Run:  ~/.conda/envs/HCI_Project/bin/python engine/hub.py
"""

import json
import socket
import threading

HOST, PORT = "127.0.0.1", 9000

clients: dict[str, socket.socket] = {}
last_screen: dict = {}  # replayed to parts that connect later
lock = threading.Lock()  # clients is shared between threads


def send(role: str, msg: dict) -> None:
    with lock:
        conn = clients.get(role)
    if conn:
        try:
            conn.sendall((json.dumps(msg) + "\n").encode())
        except OSError:
            pass


def route(role: str, msg: dict) -> None:
    kind = msg.get("kind")
    if kind == "frame":  # phone camera → pose
        send("pose", msg)
    elif kind == "event":  # pose / bluetooth → phone
        if msg["event"].get("type") != "hand":  # the hand cursor is ~12 messages a second
            print(f"[{role}] {msg['event']}")
        send("bridge", msg)
    elif kind == "screen":  # phone → pose and bluetooth, so they know which screen is active
        last_screen.update(msg)
        send("pose", msg)
        send("bluetooth", msg)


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
                    print(f"{role} connected from {addr[0]}")
                    if last_screen and role != "bridge":
                        send(role, last_screen)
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


def main() -> None:
    server = socket.socket()
    server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    server.bind((HOST, PORT))
    server.listen(5)
    print(f"hub listening on {HOST}:{PORT}")
    while True:
        conn, addr = server.accept()
        # One thread per part, so a slow part never blocks the others.
        threading.Thread(target=handle, args=(conn, addr), daemon=True).start()


if __name__ == "__main__":
    main()
