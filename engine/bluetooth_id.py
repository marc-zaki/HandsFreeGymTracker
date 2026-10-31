"""Bluetooth: discover nearby devices and capture the user's ID (Lab 3: Bleak).

Keeps scanning. When a phone is close (strong signal) while the app is on the login screen, the
closest one is logged in:
  login:found {name, device, mac}

Anyone can log in, no registration: phones are named "<Name>’s iPhone" by default, so the
person's name comes from the device name. engine/users.json is only for overrides
(a renamed phone, a nickname). New names get their voice lines recorded on the fly (macOS `say`).

macOS hides real MAC addresses from apps; Bleak reports a stable per-Mac device UUID instead,
which is used as the device ID.

Run:  ~/.conda/envs/HCI_Project/bin/python engine/bluetooth_id.py [--rssi -65] [--list]
"""

import argparse
import asyncio
import json
import re
import subprocess
import threading
import time
from pathlib import Path

from bleak import BleakScanner

from link import Link

USERS = json.loads((Path(__file__).parent / "users.json").read_text())
VOICE_DIR = Path(__file__).parent.parent / "app" / "public" / "voice"
PHONE = re.compile(r"^(.+?)['’]s\s+(iphone|ipad|galaxy|pixel|phone)\b", re.IGNORECASE)


def normalise(name: str) -> str:
    # iOS uses a curly apostrophe in "Marc’s iPhone".
    return name.replace("’", "'").strip().lower()


OVERRIDES = {normalise(device): user["name"] for device, user in USERS.items() if not device.startswith("_")}


def person(device_name: str) -> str | None:
    """Who a device belongs to: an override, else the name in "<Name>’s iPhone". Earbuds and
    watches ("Marc’s AirPods") are ignored: only a phone identifies the person at the gym phone."""
    if normalise(device_name) in OVERRIDES:
        return OVERRIDES[normalise(device_name)]
    m = PHONE.match(device_name.strip())
    return m.group(1).strip() if m else None


def slug(text: str) -> str:  # same as app/src/ui.ts and app/scripts/make-voice.mjs
    return re.sub(r"[^a-z0-9.]+", "-", text.lower()).strip("-")


def record_voice(name: str) -> None:
    """Record this person's lines in the app's voice (iOS can only play recorded clips)."""
    voice = (VOICE_DIR / ".voice").read_text() if (VOICE_DIR / ".voice").exists() else "Samantha"
    for line in (f"Is this you, {name}?", f"Welcome back, {name}.", f"Workout saved, {name}.", name):
        out = VOICE_DIR / f"{slug(line)}.mp3"
        if out.exists():
            continue
        tmp = VOICE_DIR / ".tmp-bt.aiff"
        subprocess.run(["say", "-v", voice, "-o", str(tmp), line], check=True)
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(tmp), "-ac", "1", "-ar", "24000", "-b:a", "64k", str(out)], check=True)
        tmp.unlink(missing_ok=True)
        print(f"recorded voice: {line}")


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--rssi", type=int, default=-65, help="how close counts as 'walked up' (dBm; -40 is very close)")
    ap.add_argument("--list", action="store_true", help="print every device discovered")
    args = ap.parse_args()

    link = Link("bluetooth")
    state = {"screen": ""}

    def receive():
        for msg in link.messages():
            if msg["kind"] == "screen":
                state["screen"] = msg.get("id", "")

    threading.Thread(target=receive, daemon=True).start()

    seen: dict[str, str] = {}
    near: dict[str, tuple[int, float, str, str]] = {}  # address → (rssi, time, device name, person)
    last_login = 0.0

    def found(device, adv):
        name = device.name or adv.local_name
        if not name:
            return
        if args.list and seen.get(device.address) != name:
            print(f"discovered {name} ({device.address}) {adv.rssi} dBm")
        seen[device.address] = name
        who = person(name)
        if who and adv.rssi >= args.rssi:
            near[device.address] = (adv.rssi, time.time(), name, who)

    async with BleakScanner(detection_callback=found):
        print("bluetooth: scanning; any phone named \"<Name>’s iPhone\" can log in")
        while True:
            await asyncio.sleep(1)
            now = time.time()
            for addr in [a for a, v in near.items() if now - v[1] > 3]:
                del near[addr]  # out of range, or the phone went quiet
            # Log in the closest phone, only on the login screen, at most every 5 s.
            if not near or state["screen"] != "00" or now - last_login < 5:
                continue
            # Everyone in range, closest first; the app offers the closest and lets you swipe.
            ranked = sorted(near.items(), key=lambda kv: -kv[1][0])
            people, names = [], set()
            for addr, (rssi, _, name, who) in ranked:
                if who not in names:
                    names.add(who)
                    people.append({"name": who, "device": name.replace("’", "'"), "mac": addr, "rssi": rssi})
            last_login = now
            for p in people:
                await asyncio.to_thread(record_voice, p["name"])
            print("nearby: " + ", ".join(f"{p['name']} ({p['rssi']} dBm)" for p in people))
            link.event(type="login:found", **people[0], nearby=people)


if __name__ == "__main__":
    asyncio.run(main())
