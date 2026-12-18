"""
P5/P95 percentile SELF-calibration.

This normalizes the user's OBSERVED eye-movement RANGE to [0, 1]. It is NOT an
absolute screen-position calibration: it does not know where on the screen the
user is looking, only how far along their own observed range a ratio sits.

Design:
  - Separate rolling buffers for horizontal (x) and vertical (y) samples.
  - Only valid samples are added (the caller decides validity).
  - Percentiles use the 5th and 95th values so occasional outliers (blinks,
    glitches) don't define the range the way raw min/max would.
  - normalize() returns a clamped [0, 1] value, or None if not enough samples.
  - Zero / tiny range is handled (returns the neutral 0.5 instead of dividing).
"""

from collections import deque

from .config import GazeConfig


def _percentile(sorted_vals, p):
    """Linear-interpolation percentile (p in 0..100) for a sorted list."""
    n = len(sorted_vals)
    if n == 0:
        return None
    if n == 1:
        return sorted_vals[0]
    rank = (p / 100.0) * (n - 1)
    lo = int(rank)
    hi = min(lo + 1, n - 1)
    frac = rank - lo
    return sorted_vals[lo] + frac * (sorted_vals[hi] - sorted_vals[lo])


class PercentileCalibrator:
    def __init__(self, cfg=None):
        self.cfg = cfg or GazeConfig()
        self.buf_x = deque(maxlen=self.cfg.calib_buffer)
        self.buf_y = deque(maxlen=self.cfg.calib_buffer)

    def add_sample(self, h, v):
        if h is not None:
            self.buf_x.append(float(h))
        if v is not None:
            self.buf_y.append(float(v))

    @property
    def count(self):
        """Number of complete (x and y) samples available."""
        return min(len(self.buf_x), len(self.buf_y))

    def _p5_p95(self, buf):
        if len(buf) < self.cfg.calib_min_samples:
            return None
        s = sorted(buf)
        return _percentile(s, 5), _percentile(s, 95)

    def _normalize(self, value, buf):
        if value is None:
            return None
        pr = self._p5_p95(buf)
        if pr is None:
            return None                      # insufficient samples
        p5, p95 = pr
        rng = p95 - p5
        if rng < self.cfg.calib_min_range:   # zero / tiny range
            return 0.5
        n = (value - p5) / rng
        return min(1.0, max(0.0, n))         # clamp to [0, 1]

    def normalize_x(self, value):
        return self._normalize(value, self.buf_x)

    def normalize_y(self, value):
        return self._normalize(value, self.buf_y)

    def ready(self):
        return (self._p5_p95(self.buf_x) is not None
                and self._p5_p95(self.buf_y) is not None)

    def progress(self):
        """0..1 progress toward the minimum sample count."""
        need = self.cfg.calib_min_samples
        if need <= 0:
            return 1.0
        return min(1.0, self.count / float(need))

    def reset(self):
        self.buf_x.clear()
        self.buf_y.clear()
