"""No-mic, no-model check of voice.py's logic.   Run:  python engine/selftest_voice.py"""

import voice
from voice import Gate, interpret, parse_number

bad = 0


def check(name, got, want):
    global bad
    ok = got == want
    bad += not ok
    print(("  ok   " if ok else "  FAIL ") + name + ("" if ok else f"  got {got!r}, want {want!r}"))


for said, n in [("one seventy eight", "178"), ("one hundred and seventy", "170"), ("sixty five", "65"),
                ("seventy four point five", "74.5"), ("two hundred", "200"), ("one eighty", "180"),
                ("178", "178"), ("fifty", "50"), ("marc", None), ("squat", None)]:
    check(f"number: {said}", parse_number(said), n)

check("yes -> command", interpret("yes", 0.9), {"type": "voice", "cmd": "yes"})
check("next set -> nextSet", interpret("next set", 0.9), {"type": "voice", "cmd": "nextSet"})
check("heard 'next said' -> nextSet", interpret("next said", 0.9), {"type": "voice", "cmd": "nextSet"})
check("squad -> Squat", interpret("squad", 0.9)["text"], "Squat")
check("unsure command ignored", interpret("no", 0.3), None)
check("name -> answer", interpret("marc", 0.9), {"type": "voice:answer", "text": "Marc", "confidence": 0.9})
check("number -> answer", interpret("one seventy eight", 0.8), {"type": "voice:answer", "text": "178", "confidence": 0.8})
check("empty ignored", interpret("  ", 1), None)

g = Gate()
check("mic open at start", g.open(0), True)
g.set(True, 10)
check("closed while app speaks", g.open(11), False)
g.set(False, 12)
check("closed during tail", g.open(12 + voice.TAIL - 0.1), False)
check("open after tail", g.open(12 + voice.TAIL + 0.1), True)

print("\nALL GOOD" if not bad else f"\n{bad} FAILED")
raise SystemExit(bad)
