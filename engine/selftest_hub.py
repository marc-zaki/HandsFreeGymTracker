"""Socket test for hub.py: fake parts for every role connect to the real hub and we check who
receives what. No camera, no models.   Run:  python engine/selftest_hub.py"""

import json
import socket
import threading
import time

import hub

ROLES = ["bridge", "pose", "vision", "face", "gaze", "voice", "bluetooth", "profiles", "study", "unity"]


class Fake:
    """A fake part: connects, says hello, records everything the hub sends it."""

    def __init__(self, role: str, port: int):
        self.role, self.got = role, []
        self.sock = socket.create_connection(("127.0.0.1", port))
        self.send(kind="hello", role=role)
        threading.Thread(target=self._read, daemon=True).start()

    def send(self, **msg):
        self.sock.sendall((json.dumps(msg) + "\n").encode())

    def _read(self):
        buf = b""
        try:
            while chunk := self.sock.recv(65536):
                buf += chunk
                while b"\n" in buf:
                    line, buf = buf.split(b"\n", 1)
                    self.got.append(json.loads(line))
        except OSError:
            pass

    def drop(self):
        """Really disconnect (close() alone does not while the reader thread is blocked in recv)."""
        self.sock.shutdown(socket.SHUT_RDWR)
        self.sock.close()

    def kinds(self):
        return [m["kind"] for m in self.got]


fails = 0


def check(name: str, ok: bool) -> None:
    global fails
    fails += not ok
    print(("  ok   " if ok else "  FAIL ") + name)


def who_got(parts: dict, kind: str, since: int = 0) -> set:
    time.sleep(0.25)  # let the hub threads deliver
    return {r for r, p in parts.items() if kind in p.kinds()[since:]}


def main() -> int:
    server = hub.make_server(0)
    port = server.getsockname()[1]
    threading.Thread(target=hub.serve, args=(server,), daemon=True).start()
    check("hub binds 0.0.0.0 so the Unity laptop can connect", server.getsockname()[0] == "0.0.0.0")
    ip = hub.wifi_ip()
    check(f"wifi_ip() gives an IPv4 address ({ip})", ip.count(".") == 3)

    parts = {r: Fake(r, port) for r in ROLES}
    time.sleep(0.3)
    everyone = set(ROLES)

    def reset():
        for p in parts.values():
            p.got.clear()

    parts["bridge"].send(kind="frame", w=1, h=1, jpeg="x")
    check("frame goes to pose, vision, face, gaze only", who_got(parts, "frame") == {"pose", "vision", "face", "gaze"})
    reset()

    parts["pose"].send(kind="event", event={"type": "rep", "move": "squat", "score": 0.9})
    check("event from pose goes to bridge, unity, profiles, study (not back to pose)",
          who_got(parts, "event") == {"bridge", "unity", "profiles", "study"})
    reset()

    parts["profiles"].send(kind="event", event={"type": "profile:loaded", "name": "Marc"})
    check("event from profiles reaches the phone and unity, not itself",
          who_got(parts, "event") == {"bridge", "unity", "study"})
    reset()

    parts["bridge"].send(kind="screen", id="04", exercise="squat")
    check("screen goes to every part except the sender", who_got(parts, "screen") == everyone - {"bridge"})
    reset()

    parts["study"].send(kind="mode", technique="object")
    check("mode goes to every part except the sender", who_got(parts, "mode") == everyone - {"study"})
    reset()

    parts["bridge"].send(kind="profile", op="login", name="Marc")
    check("profile goes to the profiles part only", who_got(parts, "profile") == {"profiles"})
    reset()

    # a part that connects later is told the last screen and mode
    late = Fake("late", port)
    time.sleep(0.3)
    got = {m["kind"]: m for m in late.got}
    check("late part is sent the last screen", got.get("screen", {}).get("id") == "04")
    check("late part is sent the last mode", got.get("mode", {}).get("technique") == "object")
    bridge2 = Fake("bridge", port)  # the phone's relay reconnecting must not be replayed to
    time.sleep(0.3)
    check("a reconnecting bridge is not sent the replay", bridge2.got == [])
    parts["bridge"] = bridge2
    reset()

    # one part disconnecting must not hurt the others
    parts["face"].drop()
    time.sleep(0.3)
    parts["bridge"].send(kind="frame", w=1, h=1, jpeg="x")
    check("after face disconnects, frames still reach pose, vision, gaze",
          who_got(parts, "frame") == {"pose", "vision", "gaze"})
    reset()

    # a part sending garbage is dropped; the rest keep working
    parts["vision"].sock.sendall(b"this is not json\n")
    time.sleep(0.3)
    parts["bridge"].send(kind="frame", w=1, h=1, jpeg="x")
    check("a part sending bad JSON is dropped, others unaffected", who_got(parts, "frame") == {"pose", "gaze"})

    print("\nALL GOOD" if not fails else f"\n{fails} FAILED")
    return 1 if fails else 0


if __name__ == "__main__":
    raise SystemExit(main())
