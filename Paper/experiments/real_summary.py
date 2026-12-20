"""Summarise real_data.py output (one or more real_clips.csv files) into the numbers used in the paper.

Run:  python Paper/experiments/real_summary.py Paper/experiments/real_clips.csv
"""

import sys

import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

JOINTS = ["shoulder", "elbow", "wrist", "hip", "knee", "ankle"]
COUNTER = {"curl": "curl", "press": "press", "squat": "squat", "pushup": "pushup"}

df = pd.concat([pd.read_csv(f) for f in sys.argv[1:]], ignore_index=True)
df = df[df.exercise.isin(COUNTER)].copy()
df["reps"] = [r[f"reps_{COUNTER[r.exercise]}"] for _, r in df.iterrows()]
df["faults"] = [r[f"faults_{COUNTER[r.exercise]}"] for _, r in df.iterrows()]
df["sigma_med"] = df[[f"sigma_{j}" for j in JOINTS]].median(axis=1)

print(f"clips: {len(df)}  subjects: {df.subject.nunique()}  exercises: {df.groupby('exercise').size().to_dict()}")
print(f"duration: median {df.duration_s.median():.0f} s per clip, total {df.duration_s.sum() / 60:.0f} min at 12 fps")
print(f"frames with a detected body: mean {df.detect_rate.mean():.1%}, clips below 90%: {(df.detect_rate < 0.9).mean():.0%}\n")

print("== jitter sigma (fraction of frame; 480 px wide => x480 for px)")
allj = df[[f"sigma_{j}" for j in JOINTS]].values.ravel()
allj = allj[~np.isnan(allj)]
print(f"all joints: median {np.median(allj):.4f} ({np.median(allj) * 480:.1f} px), p90 {np.percentile(allj, 90):.4f}, p99 {np.percentile(allj, 99):.4f}")
for j in JOINTS:
    v = df[f"sigma_{j}"].dropna()
    print(f"  {j:9s} median {v.median():.4f}  p90 {v.quantile(.9):.4f}")
for lv in (0.005, 0.01, 0.02, 0.03):
    print(f"  clips with median-joint sigma <= {lv}: {(df.sigma_med <= lv).mean():.0%}")
print("by view (median-joint sigma):", df.groupby("view").sigma_med.median().round(4).to_dict())
print("by exercise:", df.groupby("exercise").sigma_med.median().round(4).to_dict(), "\n")

print("== reps counted by the engine (clips, mean, share of zero-rep clips)")
for ex in COUNTER:
    for view in ("front", "side", "diag"):
        s = df[(df.exercise == ex) & (df.view == view)].reps
        if len(s):
            print(f"  {ex:7s} {view:5s} n={len(s):3d} mean {s.mean():5.1f} median {s.median():4.1f} zero {np.mean(s == 0):.0%}")

print("\n== agreement between the three views of the same set (same subject, exercise, form)")
print("   no true rep counts exist, so a counter that is right should give similar counts from every view.")
print("   agree = max-min <= max(1, 20% of max)")
for ex in COUNTER:
    g = df[df.exercise == ex].pivot_table(index=["subject", "quality"], columns="view", values="reps")
    g = g.dropna()
    if not len(g):
        continue
    hi, lo = g.max(axis=1), g.min(axis=1)
    agree = ((hi - lo) <= np.maximum(1, 0.2 * hi)).mean()
    print(f"  {ex:7s} sets {len(g):3d}: all three views agree in {agree:.0%}; median spread {(hi - lo).median():.1f} reps")

print("\n== fault events per clip, labelled good vs bad form (engine's own faults: squat depth/knees-out)")
for ex in COUNTER:
    a = df[(df.exercise == ex) & (df.quality == "good")].faults
    b = df[(df.exercise == ex) & (df.quality == "bad")].faults
    if len(a) and len(b):
        p = mannwhitneyu(b, a, alternative="greater").pvalue if (a.sum() + b.sum()) else float("nan")
        print(f"  {ex:7s} good n={len(a):3d} any-fault {np.mean(a > 0):.0%} mean {a.mean():5.1f} | bad n={len(b):3d} any-fault {np.mean(b > 0):.0%} mean {b.mean():5.1f} | one-sided Mann-Whitney p={p:.3f}")
