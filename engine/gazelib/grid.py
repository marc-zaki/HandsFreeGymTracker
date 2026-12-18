"""
Grid mapping (3 cols x 4 rows = 12 cells), EMA smoothing, and a dwell-time /
hysteresis cell stabilizer to stop the output flickering at cell borders.

Cell numbering: row-major, top-left = 0, bottom-right = 11.
  nx=0,ny=0 -> cell 0 (top-left)
  nx=1,ny=1 -> cell 11 (bottom-right)
"""

from .config import GazeConfig


def _clamp_int(value, lo, hi):
    v = int(value)
    if v < lo:
        return lo
    if v > hi:
        return hi
    return v


def map_to_cell(nx, ny, cols=3, rows=4):
    """Map normalized (nx, ny) in [0, 1] to a cell index 0..(cols*rows-1)."""
    col = _clamp_int(nx * cols, 0, cols - 1)
    row = _clamp_int(ny * rows, 0, rows - 1)
    return row * cols + col


class EMASmoother:
    """Exponential moving average. Ignores None (holds the last value)."""

    def __init__(self, alpha=0.3):
        self.alpha = alpha
        self.s = None

    def update(self, value):
        if value is None:
            return self.s
        if self.s is None:
            self.s = value
        else:
            self.s = self.alpha * value + (1.0 - self.alpha) * self.s
        return self.s

    def reset(self):
        self.s = None


class CellStabilizer:
    """
    Dwell-time hysteresis: the emitted cell only changes once a *different*
    candidate cell has persisted for `dwell_frames` consecutive updates. This
    prevents rapid flicker when the gaze sits on a boundary.
    """

    def __init__(self, dwell_frames=3):
        self.dwell = max(1, dwell_frames)
        self.current = None
        self.candidate = None
        self.count = 0

    def update(self, cell):
        if cell is None:
            return self.current
        if self.current is None:          # first real value: accept immediately
            self.current = cell
            return self.current
        if cell == self.current:
            self.candidate = None
            self.count = 0
            return self.current
        # cell differs from current -> count how long the new candidate persists
        if cell == self.candidate:
            self.count += 1
        else:
            self.candidate = cell
            self.count = 1
        if self.count >= self.dwell:
            self.current = cell
            self.candidate = None
            self.count = 0
        return self.current

    def reset(self):
        self.current = None
        self.candidate = None
        self.count = 0
