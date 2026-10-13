"""Weighted scorecard, hard gates, thresholds and baseline regression checks."""
from __future__ import annotations
import operator

OPS = {">=": operator.ge, "<=": operator.le, "==": operator.eq, ">": operator.gt, "<": operator.lt}


def get(m: dict, path: str):
    for k in path.split("."):
        m = m[k]
    return m


def score(m: dict, cfg: dict, baseline: dict | None = None) -> dict:
    gates = []
    for g in cfg["hard_gates"]:
        v = get(m, g["metric"])
        gates.append({**g, "value": v, "passed": bool(OPS[g["op"]](v, g["value"]))})
    thresholds = []
    for t in cfg["thresholds"]:
        v = get(m, t["metric"])
        thresholds.append({**t, "value": v, "passed": bool(OPS[t["op"]](v, t["value"]))})
    comps, total = [], 0.0
    for w in cfg["weights"]:
        v = get(m, w["metric"])
        if w.get("invert"):  # lower is better, normalised against a budget
            v = max(0.0, 1 - v / w["budget"])
        comps.append({"metric": w["metric"], "weight": w["weight"], "normalised": round(v, 4)})
        total += w["weight"] * v
    wsum = sum(w["weight"] for w in cfg["weights"])
    weighted = round(100 * total / wsum, 2)
    regress = []
    if baseline:
        for r in cfg["regression"]["metrics"]:
            b, v = get(baseline["metrics"], r["metric"]), get(m, r["metric"])
            delta = round(v - b, 4)
            bad = (-delta if r.get("higher_is_better", True) else delta) > r["tolerance"]
            regress.append({**r, "baseline": b, "value": v, "delta": delta, "passed": not bad})
    min_score = cfg["min_weighted_score"]
    passed = (all(g["passed"] for g in gates) and all(t["passed"] for t in thresholds)
              and all(r["passed"] for r in regress) and weighted >= min_score)
    return {"weighted_score": weighted, "min_weighted_score": min_score, "components": comps,
            "hard_gates": gates, "thresholds": thresholds, "regression": regress,
            "verdict": "PASS" if passed else "FAIL"}
