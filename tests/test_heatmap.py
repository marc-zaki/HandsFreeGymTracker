r"""
Tests for the proposed gaze-heatmap integration in integration/profiles.py
(Susanna's patch for Marc's engine/profiles.py). No sockets, no camera.

Covers: cell counting, separate per-screen counts, invalid cells, screen
switching (flush on change), and batched persistence (not written per frame).

Run:
    .\.venv\Scripts\python.exe -m unittest tests.test_heatmap -v
"""

import os
import sys
import shutil
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INTEG = os.path.join(ROOT, "integration")
if INTEG not in sys.path:
    sys.path.insert(0, INTEG)

# Point the store at a temp dir BEFORE importing (STORE is read at import time).
_TMP = tempfile.mkdtemp(prefix="profiles_test_")
os.environ["PROFILES_DIR"] = _TMP

import profiles  # the patched copy in integration/


def tearDownModule():
    shutil.rmtree(_TMP, ignore_errors=True)


class FakeLink:
    def __init__(self):
        self.events = []

    def event(self, **kw):
        self.events.append(kw)


class TestGazeHeatmap(unittest.TestCase):
    def test_counting_and_separate_screens(self):
        h = profiles.GazeHeatmap()
        self.assertTrue(h.add("04", 7))
        self.assertTrue(h.add("04", 7))
        self.assertTrue(h.add("04", 0))
        self.assertTrue(h.add("05", 11))
        data = h.take()
        self.assertEqual(data["04"][7], 2)
        self.assertEqual(data["04"][0], 1)
        self.assertEqual(data["05"][11], 1)
        self.assertEqual(len(data["04"]), 12)
        # take() clears
        self.assertTrue(h.empty())
        self.assertEqual(h.take(), {})

    def test_invalid_cells_rejected(self):
        h = profiles.GazeHeatmap()
        self.assertFalse(h.add("04", 12))     # out of range high
        self.assertFalse(h.add("04", -1))     # out of range low
        self.assertFalse(h.add("04", 1.5))    # float
        self.assertFalse(h.add("04", True))   # bool is not a valid cell
        self.assertFalse(h.add("04", None))   # missing
        self.assertFalse(h.add("04", "7"))    # string
        self.assertTrue(h.empty())

    def test_requires_a_screen(self):
        h = profiles.GazeHeatmap()
        self.assertFalse(h.add("", 3))        # no screen known
        self.assertFalse(h.add(None, 3))
        self.assertTrue(h.empty())


class TestHandleIntegration(unittest.TestCase):
    def setUp(self):
        self.link = FakeLink()
        self.st = profiles.new_state()
        self.name = "susanna_test"
        profiles.delete(self.name)
        self.t = 1000.0

    def tearDown(self):
        profiles.delete(self.name)

    def _login(self):
        profiles.handle({"kind": "profile", "op": "login", "name": self.name},
                        self.st, self.link, now=self.t)

    def _screen(self, sid):
        profiles.handle({"kind": "screen", "id": sid}, self.st, self.link, now=self.t)

    def _gaze(self, cell, now=None):
        profiles.handle({"kind": "event", "event": {"type": "gaze", "x": 0.5,
                         "y": 0.5, "cell": cell}}, self.st, self.link,
                        now=self.t if now is None else now)

    def test_login_emits_profile_loaded(self):
        self._login()
        self.assertTrue(any(e.get("type") == "profile:loaded" for e in self.link.events))

    def test_batched_not_written_per_frame(self):
        self._login()
        self._screen("04")
        for _ in range(5):
            self._gaze(7)          # still within FLUSH_EVERY -> in memory only
        on_disk = profiles.read(self.name)
        self.assertEqual(on_disk["heatmap"].get("04", [0] * 12)[7], 0,
                         "counts must NOT be flushed per frame")
        self.assertEqual(self.st["heat"].pending["04"][7], 5)

    def test_flush_on_screen_change(self):
        self._login()
        self._screen("04")
        for _ in range(5):
            self._gaze(7)
        self._screen("05")         # screen change -> flush prior screen's counts
        on_disk = profiles.read(self.name)
        self.assertEqual(on_disk["heatmap"]["04"][7], 5)
        self.assertNotIn("05", on_disk["heatmap"])   # nothing counted on 05 yet

    def test_periodic_flush_and_accumulation(self):
        self._login()
        self._screen("04")
        for _ in range(3):
            self._gaze(2)
        # advance the clock past FLUSH_EVERY; the next gaze triggers a flush (and counts)
        self._gaze(2, now=self.t + profiles.FLUSH_EVERY + 1)
        on_disk = profiles.read(self.name)
        self.assertEqual(on_disk["heatmap"]["04"][2], 4)
        # a second batch on the same screen ADDS to the stored total
        self.st["last_flush"] = self.t + 100
        self._gaze(2, now=self.t + 100)
        profiles._flush(self.st, now=self.t + 100)
        self.assertEqual(profiles.read(self.name)["heatmap"]["04"][2], 5)

    def test_invalid_cell_in_stream_not_counted(self):
        self._login()
        self._screen("04")
        self._gaze(99)             # invalid
        self._gaze(3)              # valid
        profiles._flush(self.st)
        hm = profiles.read(self.name)["heatmap"]["04"]
        self.assertEqual(hm[3], 1)
        self.assertEqual(sum(hm), 1)

    def test_gaze_before_screen_is_dropped(self):
        self._login()
        self._gaze(5)              # no screen set yet
        profiles._flush(self.st)
        hm = profiles.read(self.name)["heatmap"]
        self.assertEqual(hm, {})

    def test_delete_discards_and_removes(self):
        self._login()
        self._screen("06")
        self._gaze(1)
        self._gaze(1)
        profiles.handle({"kind": "profile", "op": "delete", "name": self.name},
                        self.st, self.link, now=self.t)
        self.assertIsNone(profiles.read(self.name))     # profile erased
        self.assertEqual(self.st["current"], "")
        self.assertTrue(self.st["heat"].empty())        # in-memory counts discarded

    def test_switching_user_flushes_previous(self):
        # login A, count, then login B -> A's counts must be saved.
        self._login()
        self._screen("04")
        self._gaze(8)
        self._gaze(8)
        other = "other_test"
        profiles.delete(other)
        profiles.handle({"kind": "profile", "op": "login", "name": other},
                        self.st, self.link, now=self.t)
        try:
            self.assertEqual(profiles.read(self.name)["heatmap"]["04"][8], 2)
            self.assertEqual(self.st["current"], other)
        finally:
            profiles.delete(other)


if __name__ == "__main__":
    unittest.main(verbosity=2)
