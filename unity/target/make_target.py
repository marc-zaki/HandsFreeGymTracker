"""make_target.py  (Androws, Phase IV - Unity AR)

Draws the printable Vuforia image target: unity/target/gym_target.png
(2000 x 2000 px = 20 x 20 cm at 254 dpi).

Why it looks busy: Vuforia finds the image by its FEATURE POINTS, i.e. sharp
high-contrast corners. Many random shapes in different greys give lots of
corners, and because they are random there is no repeating pattern that could
be confused with itself. Vuforia uses only brightness, so contrast matters,
not colour. The dumbbells and title make it gym-related.

The random seed is fixed, so every run draws exactly the same image (the same
image must be uploaded to the Target Manager and printed).

Run:  py -3.12 unity/target/make_target.py      (needs: pip install pillow)
"""

import os
import random

from PIL import Image, ImageDraw, ImageFont

SIZE = 2000
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "gym_target.png")
rng = random.Random(484)  # fixed seed (CS484)

img = Image.new("RGB", (SIZE, SIZE), "white")
d = ImageDraw.Draw(img)


def grey():
    """A random dark or light grey (never mid-grey, so edges stay high-contrast)."""
    v = rng.choice([rng.randint(0, 70), rng.randint(185, 255)])
    return (v, v, v)


# 1) Background: random triangles and quadrilaterals = many corners.
for _ in range(900):
    cx, cy = rng.randint(0, SIZE), rng.randint(0, SIZE)
    r = rng.randint(15, 90)
    points = [(cx + rng.randint(-r, r), cy + rng.randint(-r, r)) for _ in range(rng.choice([3, 4]))]
    d.polygon(points, fill=grey())

# 2) Random circles and rings of different sizes.
for _ in range(220):
    cx, cy, r = rng.randint(0, SIZE), rng.randint(0, SIZE), rng.randint(8, 45)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=grey(), width=rng.randint(3, 10))


def dumbbell(cx, cy, length, angle_deg):
    """A dumbbell silhouette (bar + 2 plates each side), drawn on its own layer and rotated."""
    layer = Image.new("RGBA", (length + 80, 260), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer)
    mid_y = 130
    ld.rectangle([40, mid_y - 14, length + 40, mid_y + 14], fill=(20, 20, 20, 255))      # bar
    for x in (40, length - 20):                                                          # outer plates
        ld.rounded_rectangle([x, mid_y - 110, x + 60, mid_y + 110], 12, fill=(10, 10, 10, 255))
    for x in (105, length - 85):                                                         # inner plates
        ld.rounded_rectangle([x, mid_y - 80, x + 40, mid_y + 80], 10, fill=(60, 60, 60, 255))
    layer = layer.rotate(angle_deg, expand=True)
    img.paste(layer, (cx - layer.width // 2, cy - layer.height // 2), layer)


# 3) Three dumbbells at different angles (asymmetric on purpose).
dumbbell(620, 560, 700, 18)
dumbbell(1420, 1180, 620, -32)
dumbbell(700, 1520, 520, 70)

# 4) Title on a white band.
try:
    font = ImageFont.truetype("arialbd.ttf", 120)
    small = ImageFont.truetype("arial.ttf", 60)
except OSError:
    font = small = ImageFont.load_default()
d.rectangle([0, 860, SIZE, 1080], fill="white")
d.text((SIZE // 2, 930), "HANDS-FREE GYM TRACKER", font=font, fill="black", anchor="mm")
d.text((SIZE // 2, 1030), "CS484 Phase IV - AR target", font=small, fill=(40, 40, 40), anchor="mm")

# 5) Thick black frame: makes the paper edge easy to find, and shows where to cut.
d.rectangle([0, 0, SIZE - 1, SIZE - 1], outline="black", width=40)

img.save(OUT, dpi=(254, 254))
print("saved", OUT, img.size)
