"""Shared plumbing for the parts that watch the camera (vision, face, gaze): connect to the hub,
keep only the newest frame (old ones are dropped if processing falls behind), and track which
screen the phone is on and which technique the study has switched on."""

import base64
import threading

import cv2
import numpy as np

from link import Link


class FramePart:
    def __init__(self, role: str):
        self.link = Link(role)
        self.screen = ""
        self.exercise = ""
        self.technique = "both"  # study: "gesture" (hands only), "object" (YOLO only) or "both"
        self._latest = None
        self._cond = threading.Condition()
        threading.Thread(target=self._receive, daemon=True).start()

    def _receive(self):
        for msg in self.link.messages():
            if msg["kind"] == "frame":
                with self._cond:
                    self._latest = msg
                    self._cond.notify()
            elif msg["kind"] == "screen":
                self.screen = msg.get("id", "")
                self.exercise = msg.get("exercise") or ""
            elif msg["kind"] == "mode":
                self.technique = msg.get("technique", "both")
                print(f"{self.link.role}: technique = {self.technique}")
            else:
                self.on_message(msg)

    def on_message(self, msg: dict) -> None:
        """Other hub messages (events, profile updates). Override if needed."""

    def frames(self):
        """Yield (BGR image, receive time) forever, newest frame only."""
        import time

        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._latest is not None)
                msg, self._latest = self._latest, None
            img = cv2.imdecode(np.frombuffer(base64.b64decode(msg["jpg"]), np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                yield img, time.time()
