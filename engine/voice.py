"""Voice: real speech recognition for the Mac (Vosk, offline). A hub part that listens to the Mac
microphone and sends the phone the same events the Mac remote's keys simulate:

  voice {cmd}                    yes no back pause skip done nextSet
  voice:answer {text, confidence}  anything else: a name, a number ("178", "74.5"), an exercise

The phone says when it is speaking ({"kind":"mute","on":true}, relayed by the hub): the mic is
ignored then and for TAIL seconds after, so the app never answers its own question.

Needs:  pip install vosk sounddevice
        engine/models/vosk-model-small-en-us-0.15/   (https://alphacephei.com/vosk/models)
Run as a part:   python engine/voice.py        (start.sh does it; SKIP="voice" leaves it out)
"""

import json
import os
import queue
import threading
import time
from pathlib import Path

RATE = 16000
TAIL = 0.7  # seconds of mic ignored after the app stops speaking (room echo)
MIN_CONF = 0.5  # below this a command is ignored rather than guessed
MODEL = Path(os.environ.get("VOSK_MODEL") or Path(__file__).parent / "models" / "vosk-model-small-en-us-0.15")

COMMANDS = {
    "yes": "yes", "yeah": "yes", "yep": "yes", "correct": "yes", "right": "yes",
    "no": "no", "nope": "no", "wrong": "no",
    "back": "back", "go back": "back",
    "pause": "pause", "skip": "skip", "done": "done", "finish": "done", "finished": "done",
    "next": "nextSet", "next set": "nextSet", "next said": "nextSet", "next sat": "nextSet", "next sit": "nextSet",
}
# Vosk's usual mishearings of the exercise names.
FIXES = {"squad": "squat", "squats": "squat", "squash": "squat", "girl": "curl", "pull up": "push up", "pushup": "push up"}

UNITS = {w: i for i, w in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen".split())}
TENS = {w: 10 * i for i, w in enumerate("_ _ twenty thirty forty fifty sixty seventy eighty ninety".split()) if w != "_"}


def _int(words: list[str]) -> int | None:
    """'one seventy eight' -> 178, 'one hundred and seventy' -> 170, 'sixty five' -> 65."""
    words = [w for w in words if w != "and"]
    if not words:
        return None
    total, cur, parts = 0, 0, 0
    for w in words:
        if w in UNITS:
            cur += UNITS[w]
        elif w in TENS:
            cur += TENS[w]
        elif w == "hundred":
            cur = max(cur, 1) * 100
            total += cur
            cur = 0
        else:
            return None
        parts += 1
    total += cur
    # "one seventy eight": a lone digit then a 2-digit number reads as hundreds ("one" + 78 = 178)
    if len(words) >= 2 and "hundred" not in words and words[0] in UNITS and 0 < UNITS[words[0]] < 10:
        rest = _int(words[1:])
        if rest is not None and 10 <= rest < 100:
            return UNITS[words[0]] * 100 + rest
    return total


def parse_number(text: str) -> str | None:
    """'seventy four point five' -> '74.5'; digits pass through; anything else -> None."""
    t = text.replace("-", " ").split()
    if len(t) == 1 and t[0].replace(".", "", 1).isdigit():
        return t[0]
    whole, frac = (t[: t.index("point")], t[t.index("point") + 1 :]) if "point" in t else (t, [])
    n = _int(whole)
    if n is None:
        return None
    if not frac:
        return str(n)
    digits = [str(UNITS[w]) for w in frac if w in UNITS and UNITS[w] < 10]
    return f"{n}.{''.join(digits)}" if len(digits) == len(frac) else None


def interpret(text: str, conf: float) -> dict | None:
    """What a recognised utterance means for the app, or None to ignore it."""
    text = FIXES.get(text.strip().lower(), text.strip().lower())
    if not text:
        return None
    if text in COMMANDS:
        return {"type": "voice", "cmd": COMMANDS[text]} if conf >= MIN_CONF else None
    num = parse_number(text)
    return {"type": "voice:answer", "text": num if num is not None else text.title(), "confidence": round(conf, 2)}


class Gate:
    """Is the mic open? Closed while the app speaks and for TAIL seconds after."""

    def __init__(self):
        self.muted, self.until = False, 0.0

    def set(self, on: bool, now: float | None = None) -> None:
        self.muted = on
        if not on:
            self.until = (now if now is not None else time.time()) + TAIL

    def open(self, now: float | None = None) -> bool:
        return not self.muted and (now if now is not None else time.time()) >= self.until


def run() -> None:
    import sounddevice as sd
    from vosk import KaldiRecognizer, Model, SetLogLevel
    from link import Link

    if not MODEL.exists():
        raise SystemExit(f"voice: model not found at {MODEL}\n  download vosk-model-small-en-us-0.15 from https://alphacephei.com/vosk/models")
    SetLogLevel(-1)
    rec = KaldiRecognizer(Model(str(MODEL)), RATE)
    rec.SetWords(True)
    link, gate, audio = Link("voice"), Gate(), queue.Queue()

    def listen():  # hub messages: only the phone's mute
        for msg in link.messages():
            if msg.get("kind") == "mute":
                gate.set(bool(msg.get("on")))
                if msg.get("on"):
                    audio.put(None)  # tells the loop to drop what it half-heard

    threading.Thread(target=listen, daemon=True).start()
    with sd.RawInputStream(samplerate=RATE, blocksize=4000, dtype="int16", channels=1,
                           callback=lambda data, *_: audio.put(bytes(data))):
        print("voice: listening")
        while True:
            chunk = audio.get()
            if chunk is None:
                rec.Reset()
                continue
            if not gate.open():
                continue
            if rec.AcceptWaveform(chunk):
                r = json.loads(rec.Result())
                words = r.get("result", [])
                if not words:
                    continue
                ev = interpret(r["text"], sum(w["conf"] for w in words) / len(words))
                if ev:
                    link.event(**ev)


if __name__ == "__main__":
    run()
