"""Phase IV user study: one-way repeated-measures ANOVA, hand gestures (MediaPipe) vs object control (YOLO).

Input: trials.csv, one row per user x technique x task:
    user,technique,task,time_s,errors,satisfaction
    1,gesture,confirm,3.4,0,5
Each user's measures are averaged over the tasks, then compared across techniques with the user as the
repeated factor. With two techniques F = t^2 of a paired t-test; a third technique (e.g. voice) works unchanged.

Run:  python anova.py trials.csv        (pip install pandas statsmodels scipy)
"""

import sys

import pandas as pd
from scipy import stats
from statsmodels.stats.anova import AnovaRM

df = pd.read_csv(sys.argv[1] if len(sys.argv) > 1 else "trials.csv")
per_user = df.groupby(["user", "technique"], as_index=False)[["time_s", "errors", "satisfaction"]].mean()
print(f"{per_user.user.nunique()} users, techniques: {sorted(per_user.technique.unique())}\n")

for dv in ("time_s", "errors", "satisfaction"):
    desc = per_user.groupby("technique")[dv].agg(["mean", "std"])
    res = AnovaRM(per_user, depvar=dv, subject="user", within=["technique"]).fit().anova_table
    f, df1, df2, p = res["F Value"].iloc[0], res["Num DF"].iloc[0], res["Den DF"].iloc[0], res["Pr > F"].iloc[0]
    # partial eta squared from the F ratio
    eta = (f * df1) / (f * df1 + df2)
    print(f"== {dv}")
    print(desc.round(2).to_string())
    print(f"F({df1:.0f}, {df2:.0f}) = {f:.2f}, p = {p:.4f}, partial eta^2 = {eta:.2f}"
          f"  -> {'significant' if p < 0.05 else 'not significant'} at alpha = 0.05\n")
    print(f"LaTeX: $F({df1:.0f},{df2:.0f})={f:.2f}$, $p={p:.3f}$, $\\eta_p^2={eta:.2f}$\n")
