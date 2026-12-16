"""Client side of the hub protocol, shared by every engine part."""

import json
import os
import socket
import time

from hub import PORT

HUB_HOST = os.environ.get("HUB_HOST", "127.0.0.1")  # the parts run on the same Mac as the hub


class Link:
    def __init__(self, role: str):
        self.role = role
        self.sock = self._connect()
        self.buf = b""

    def _connect(self) -> socket.socket:
        while True:
            try:
                s = socket.create_connection((HUB_HOST, PORT))
                s.sendall((json.dumps({"kind": "hello", "role": self.role}) + "\n").encode())
                print(f"{self.role}: connected to hub")
                return s
            except OSError:
                print(f"{self.role}: hub not running, retrying…")
                time.sleep(1)

    def send(self, msg: dict) -> None:
        self.sock.sendall((json.dumps(msg) + "\n").encode())

    def event(self, **event) -> None:
        """Send an app event (same contract as app/src/events.ts) to the phone and the listeners."""
        self.send({"kind": "event", "event": event})

    def messages(self):
        """Yield messages from the hub forever."""
        while chunk := self.sock.recv(1 << 20):
            self.buf += chunk
            while b"\n" in self.buf:
                line, self.buf = self.buf.split(b"\n", 1)
                yield json.loads(line)
