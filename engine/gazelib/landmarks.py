"""
Verified MediaPipe Face Landmarker indices (478-point topology) and a helper
to read a landmark's (x, y) whether the input is a MediaPipe landmark list or
a plain {index: (x, y)} dict (used by the offline tests).

Indices confirmed earlier against test_face.jpg (all sanity checks passed).
"""

# Anatomical right eye (the person's own right eye).
RIGHT_EYE = {
    "iris": 468,
    "corner_a": 33,    # outer corner
    "corner_b": 133,   # inner corner
    "upper": 159,      # upper eyelid (mid)
    "lower": 145,      # lower eyelid (mid)
}

# Anatomical left eye.
LEFT_EYE = {
    "iris": 473,
    "corner_a": 263,   # outer corner
    "corner_b": 362,   # inner corner
    "upper": 386,
    "lower": 374,
}


def get_xy(landmarks, idx):
    """Return (x, y) for a landmark index.

    Supports:
      - a dict {index: (x, y)}   (tests / synthetic input)
      - a sequence of objects with .x and .y  (MediaPipe NormalizedLandmark)
    Coordinates are expected normalized (0..1), but the math works for pixels
    too since every ratio is scale-invariant.
    """
    if isinstance(landmarks, dict):
        return landmarks[idx]
    lm = landmarks[idx]
    return (lm.x, lm.y)
