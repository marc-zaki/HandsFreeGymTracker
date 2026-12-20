"""Real-video evaluation: run the engine's MediaPipe pose model and rep counters on real gym videos.

Dataset (CC BY 4.0): Prashanth, D. S. et al., "A Multi-View Raw Video Dataset of Seven Fitness Exercises
with Good/Bad Form Labels", Mendeley Data, V3, doi:10.17632/kgbb3yn47p.3

What it measures, per clip (frames are sampled at 12 fps and resized to 480 px wide, like the phone's):
  * landmark jitter sigma, in the same units as the synthetic noise levels (fraction of the frame, 0.005..0.03).
    Estimator: second difference of each landmark's track, sigma = 1.4826 * MAD(x[t+1] - 2x[t] + x[t-1]) / sqrt(6).
    It is exact for white noise on a smooth path; real fast motion adds to it, so it is an UPPER bound.
    MediaPipe's video mode also smooths, so this is the jitter of what the engine actually sees.
  * reps counted by the engine's own state machines (pose.Reps), and squat/knee faults.
  * no ground-truth rep counts exist in the dataset: correctness is judged by agreement between the views
    of the same set, and fault rate in clips labelled good vs bad form.

Run:   python Paper/experiments/real_data.py VIDEO_DIR [--limit N] [--out real_clips.csv]
Check: python Paper/experiments/real_data.py --selftest        (estimator on synthetic noise, no video)
"""

import argparse
import csv
import math
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

ENGINE = Path(__file__).resolve().parents[2] / "engine"
FPS, WIDTH = 12, 480
KEY = {"shoulder": (11, 12), "elbow": (13, 14), "wrist": (15, 16), "hip": (23, 24), "knee": (25, 26), "ankle": (27, 28)}
LEVELS = (0.005, 0.01, 0.02, 0.03)  # the synthetic noise levels in the paper
EXERCISE_WORDS = {"curl": "curl", "shoulder": "press", "press": "press", "squat": "squat", "push": "pushup", "row": "row", "bend": "sidebend", "tricep": "triceps"}


def sigma_hat(series: np.ndarray) -> float:
    """Robust white-noise sigma of a 1-D track from its second difference. NaNs are skipped."""
    v = np.asarray(series, float)
    ok = ~np.isnan(v)
    ok = ok[2:] & ok[1:-1] & ok[:-2]
    d2 = (v[2:] - 2 * v[1:-1] + v[:-2])[ok]
    if len(d2) < 10:
        return float("nan")
    mad = np.median(np.abs(d2 - np.median(d2)))
    return float(1.4826 * mad / math.sqrt(6))


def selftest() -> int:
    rng = np.random.default_rng(484)
    t = np.arange(0, 30, 1 / FPS)
    bad = 0
    for true in (0.005, 0.01, 0.02, 0.03):
        path = 0.15 * np.sin(2 * math.pi * 0.4 * t) + 0.5  # a rep every 2.5 s, 15% of the frame
        est = sigma_hat(path + rng.normal(0, true, len(t)))
        ok = abs(est - true) / true < 0.2
        bad += not ok
        print(("  ok   " if ok else "  FAIL ") + f"true sigma {true}: estimated {est:.4f}")
    est0 = sigma_hat(path)
    print(f"  smooth path, no noise: estimated {est0:.5f} (the bias from motion alone)")
    print("ALL GOOD" if not bad else f"{bad} FAILED")
    return bad


def parse_name(path: Path, root: Path):
    s = "/".join(path.relative_to(root).parts).lower()
    ex = next((v for k, v in EXERCISE_WORDS.items() if k in s), "unknown")
    quality = "bad" if re.search(r"(^|[^a-z])(bad|incorrect|wrong)", s) else "good" if re.search(r"(^|[^a-z])(good|correct)", s) else "?"
    view = "front" if "front" in s else "diag" if "diag" in s else "side" if re.search(r"(^|[_/\-. ])side([_/\-. ]|$)", s) else "?"
    subj = re.search(r"(?:subject|sub|s)[_\- ]?(\d+)", s) or re.search(r"(\d+)", path.stem)
    return (subj.group(1) if subj else "?"), ex, quality, view


class P:  # a landmark, as pose.py's Reps expects (x, y, z, visibility)
    def __init__(self, x, y, z, v):
        self.x, self.y, self.z, self.visibility = x, y, z, v


def process(video: Path, landmarker, pose, mp, cv2):
    cap = cv2.VideoCapture(str(video))
    src_fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    step, nxt, idx = src_fps / FPS, 0.0, 0
    lms, wls, vis, ts = [], [], [], []
    while cap.grab():
        if idx >= nxt:
            ok, frame = cap.retrieve()
            nxt += step
            if ok:
                h, w = frame.shape[:2]
                if w > WIDTH:
                    frame = cv2.resize(frame, (WIDTH, int(h * WIDTH / w)), interpolation=cv2.INTER_AREA)
                h, w = frame.shape[:2]
                t_ms = int(len(ts) * 1000 / FPS)
                res = landmarker.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), t_ms)
                ts.append(t_ms)
                if res.pose_landmarks:
                    lm, wl = res.pose_landmarks[0], res.pose_world_landmarks[0]
                    lms.append(np.array([[p.x, p.y, p.z, p.visibility] for p in lm]))
                    wls.append(np.array([[p.x, p.y, p.z] for p in wl]))
                else:
                    lms.append(None)
                    wls.append(None)
        idx += 1
    cap.release()
    n = len(ts)
    if n < 30:
        return None
    aspect = h / w
    A = np.full((n, 33, 4), np.nan)
    W = np.full((n, 33, 3), np.nan)
    for i, (a, b) in enumerate(zip(lms, wls)):
        if a is not None:
            A[i], W[i] = a, b
    detect = float(np.mean([a is not None for a in lms]))
    # jitter: only samples where the landmark is confidently visible
    jit, jitw = {}, {}
    for name, ids in KEY.items():
        s_img, s_w = [], []
        for j in ids:
            ok = A[:, j, 3] > 0.5
            for c in (0, 1):
                v = np.where(ok, A[:, j, c], np.nan)
                s_img.append(sigma_hat(v))
            for c in (0, 1, 2):
                s_w.append(sigma_hat(np.where(ok, W[:, j, c], np.nan)))
        jit[name] = float(np.nanmedian(s_img)) if not np.all(np.isnan(s_img)) else float("nan")
        jitw[name] = float(np.nanmedian(s_w)) if not np.all(np.isnan(s_w)) else float("nan")
    # counters: run the engine's own state machines on the landmark stream
    counts = {}
    for ex in ("squat", "curl", "press", "pushup"):
        reps = pose.Reps(ex)
        n_reps, faults = 0, defaultdict(int)
        for i in range(n):
            if lms[i] is None:
                continue
            lm = [P(*row) for row in A[i]]
            wl = [P(*row, 1.0) for row in W[i]]
            if not pose.body_visible(lm):
                continue
            done, fault = reps.update(lm, wl, aspect)
            n_reps += bool(done)
            if fault:
                faults[fault] += 1
        counts[ex] = (n_reps, dict(faults))
    return {"frames": n, "duration_s": round(n / FPS, 1), "detect_rate": round(detect, 3), "jit": jit, "jitw": jitw, "counts": counts, "aspect": round(aspect, 2)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("video_dir", nargs="?")
    ap.add_argument("--limit", type=int, default=0, help="stop after N clips (0 = all)")
    ap.add_argument("--out", default="real_clips.csv")
    ap.add_argument("--subjects", default="", help="only subjects LO-HI, e.g. 9-16")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        sys.exit(selftest())
    if not a.video_dir:
        ap.error("give the folder of videos")
    root = Path(a.video_dir).expanduser().resolve()
    vids = sorted(p for p in root.rglob("*") if p.suffix.lower() in (".mp4", ".mov", ".m4v") and not p.name.startswith("."))
    if a.subjects:
        lo, hi = (int(x) for x in a.subjects.split("-"))
        vids = [p for p in vids if parse_name(p, root)[0].isdigit() and lo <= int(parse_name(p, root)[0]) <= hi]
    if a.limit:
        vids = vids[: a.limit]
    print(f"{len(vids)} videos under {root}")

    sys.path.insert(0, str(ENGINE))
    import cv2
    import mediapipe as mp
    import pose
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import PoseLandmarker, PoseLandmarkerOptions, RunningMode

    rows = []
    for k, v in enumerate(vids, 1):
        # a fresh landmarker per clip: video mode keeps tracking state, which must not leak between clips
        lmk = PoseLandmarker.create_from_options(PoseLandmarkerOptions(base_options=BaseOptions(model_asset_path=str(pose.MODEL)), running_mode=RunningMode.VIDEO))
        try:
            r = process(v, lmk, pose, mp, cv2)
        finally:
            lmk.close()
        subj, ex, quality, view = parse_name(v, root)
        if r is None:
            print(f"[{k}/{len(vids)}] {v.name}: too short or unreadable, skipped")
            continue
        row = {"file": str(v.relative_to(root)), "subject": subj, "exercise": ex, "quality": quality, "view": view,
               "duration_s": r["duration_s"], "detect_rate": r["detect_rate"], "aspect": r["aspect"]}
        for name in KEY:
            row[f"sigma_{name}"] = round(r["jit"][name], 5)
            row[f"sigmaw_{name}_m"] = round(r["jitw"][name], 5)
        for e, (n_reps, faults) in r["counts"].items():
            row[f"reps_{e}"] = n_reps
            row[f"faults_{e}"] = sum(faults.values())
        rows.append(row)
        print(f"[{k}/{len(vids)}] {v.name}: {ex}/{quality}/{view} detect {r['detect_rate']:.0%} sigma(wrist) {r['jit']['wrist']:.4f} reps {r['counts'].get({'curl': 'curl', 'press': 'press', 'squat': 'squat', 'pushup': 'pushup'}.get(ex, 'squat'), (0,))[0]}")
        if k % 5 == 0 or k == len(vids):
            with open(a.out, "w", newline="") as f:
                w = csv.DictWriter(f, list(rows[0].keys()))
                w.writeheader()
                w.writerows(rows)

    # ---- summary ----
    if not rows:
        return
    print("\n== landmark jitter sigma (fraction of the frame; the synthetic levels were 0.005 to 0.03)")
    allj = [r[f"sigma_{n}"] for r in rows for n in KEY if not math.isnan(r[f"sigma_{n}"])]
    print(f"all landmarks: median {st.median(allj):.4f}, p90 {np.percentile(allj, 90):.4f}, max {max(allj):.4f}; px at {WIDTH} wide: median {st.median(allj) * WIDTH:.1f}")
    for n in KEY:
        v = [r[f"sigma_{n}"] for r in rows if not math.isnan(r[f"sigma_{n}"])]
        print(f"  {n:9s} median {st.median(v):.4f}")
    for lv in LEVELS:
        print(f"  clips with median joint sigma <= {lv}: {np.mean([st.median([r[f'sigma_{n}'] for n in KEY]) <= lv for r in rows]):.0%}")
    print("\n== reps counted by the engine, per exercise and view (clips, mean reps)")
    cnt = {"curl": "curl", "press": "press", "squat": "squat", "pushup": "pushup"}
    for ex, key in cnt.items():
        for view in ("front", "side", "diag"):
            sel = [r[f"reps_{key}"] for r in rows if r["exercise"] == ex and r["view"] == view]
            if sel:
                print(f"  {ex:7s} {view:5s} n={len(sel):3d} mean reps {st.mean(sel):.1f}  zero-rep clips {np.mean([x == 0 for x in sel]):.0%}")
    print("\n== squat depth/knee faults per clip, by labelled form quality")
    for q in ("good", "bad"):
        sel = [r["faults_squat"] for r in rows if r["exercise"] == "squat" and r["quality"] == q]
        if sel:
            print(f"  {q}: n={len(sel)} clips with any fault {np.mean([x > 0 for x in sel]):.0%}, mean fault frames {st.mean(sel):.1f}")
    print(f"\nwrote {a.out}")


if __name__ == "__main__":
    main()
