"""Pure frame helpers (no camera needed) so black-frame logic is testable."""


def frame_brightness(frame):
    """Mean pixel value of a frame, or -1.0 if the frame is None.

    Uses numpy if available; falls back to a plain mean otherwise.
    """
    if frame is None:
        return -1.0
    try:
        import numpy as np
        return float(np.mean(frame))
    except Exception:
        # Fallback: assume a nested iterable of numbers.
        total = 0.0
        count = 0
        stack = [frame]
        while stack:
            item = stack.pop()
            try:
                for sub in item:
                    stack.append(sub)
            except TypeError:
                total += float(item)
                count += 1
        return total / count if count else -1.0


def is_black(frame, threshold=10.0):
    """True if the frame is missing or effectively black (below threshold)."""
    return frame_brightness(frame) < threshold
