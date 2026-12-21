"""Fail if any headline number in README.md differs from what the code wrote to results/.

1. Every headline value in results/summary.json must appear in the README.
2. Every percentage in the README must equal some value in summary.json or results.json.
Exit code 1 on any mismatch.
"""
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.abspath(__file__))

HEADLINE_KEYS = ["file_recall_at_3_user", "chunk_hit_at_3_user", "chunk_hit_at_3_label",
                 "chunk_hit_at_10_user", "chunk_hit_at_10_label",
                 "file_recall_at_1_user_nofilter", "file_recall_at_1_user_filter"]
COUNT_KEYS = ["n_filings", "n_facts", "n_questions"]


def problems():
    readme = open(os.path.join(ROOT, "README.md")).read()
    s = json.load(open(os.path.join(ROOT, "results", "summary.json")))
    rows = json.load(open(os.path.join(ROOT, "results", "results.json")))
    out = []
    for k in HEADLINE_KEYS:
        if f"{s[k]}%" not in readme:
            out.append(f"README is missing {k} = {s[k]}%")
    for k in COUNT_KEYS:
        if not re.search(rf"(?<![\d,.]){s[k]}(?![\d.])", readme):
            out.append(f"README is missing {k} = {s[k]}")
    allowed = set()
    for k, v in s.items():
        if isinstance(v, (int, float)):
            allowed.add(float(v))
    for v in s["by_item"].values():
        allowed.update(float(x) for x in v.values())
    for r in rows:
        for k, v in r.items():
            if k.startswith(("doc_", "chunk_")):
                allowed.add(round(100 * v, 1))
    allowed.update({0.0, 25.0})  # 25% overlap is a config, not a result
    for m in re.finditer(r"(\d+(?:\.\d+)?)%", readme):
        if float(m.group(1)) not in allowed:
            out.append(f"README has {m.group(0)} which is not in results/")
    return out


if __name__ == "__main__":
    p = problems()
    for line in p:
        print("FAIL", line)
    print("README numbers check:", "FAIL" if p else "PASS")
    sys.exit(1 if p else 0)
