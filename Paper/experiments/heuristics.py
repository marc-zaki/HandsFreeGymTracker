"""Merge the heuristic-evaluation sheets: mean severity (0-4) and frequency per problem.

heuristics.csv: one row per evaluator x problem, severity 0 (not a problem) .. 4 (catastrophe).
Blank severity = that evaluator did not rate it. Frequency = evaluators who rated it 1 or higher.
Run:  python heuristics.py heuristics.csv
"""
import csv
import sys
from collections import defaultdict

rows = [r for r in csv.DictReader(open(sys.argv[1] if len(sys.argv) > 1 else "heuristics.csv")) if r["severity"].strip()]
assert all(0 <= int(r["severity"]) <= 4 for r in rows), "severity must be 0..4"
by = defaultdict(list)
for r in rows:
    by[r["id"]].append(int(r["severity"]))
n = len({r["evaluator"] for r in rows})
print(f"{n} evaluators")
for pid, s in sorted(by.items(), key=lambda kv: -sum(kv[1]) / len(kv[1])):
    print(f"{pid}  severity {sum(s) / len(s):.1f}  frequency {sum(x > 0 for x in s)}/{len(s)}")
