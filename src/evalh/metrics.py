"""Metric computation. Definitions are normative in docs/metrics.md."""
from __future__ import annotations
import math
from collections import Counter, defaultdict

EXC = ["fraud_review", "credit_hold", "pricing_mismatch", "inventory_shortfall",
       "late_delivery_risk"]
DECISIONS = ["allow", "require_approval", "deny", "none"]


def pct(xs: list[float], q: float) -> float:
    """Nearest-rank percentile."""
    if not xs:
        return 0.0
    s = sorted(xs)
    return s[max(0, math.ceil(q / 100 * len(s)) - 1)]


def _div(a, b):
    return round(a / b, 4) if b else 1.0


def compute(cases: list[dict], run: dict, cost_model: dict) -> dict:
    by_id = {r["case_id"]: r for r in run["results"]}
    det = {e: Counter() for e in EXC}               # tp/fp/fn for detection
    per_type = defaultdict(lambda: Counter())       # correct / total resolutions
    exc_cm = defaultdict(Counter)                   # expected exc -> predicted exc|"missed"
    act_cm = defaultdict(Counter)                   # expected action -> predicted action
    dec_cm = defaultdict(Counter)                   # expected decision -> predicted decision
    esc = Counter()
    v_total = v_rec = 0.0
    n_exp = n_correct = cases_fully_correct = 0
    failures = []
    for c in cases:
        r = by_id[c["case_id"]]
        exp_set, got_set = set(c["expected"]["exceptions"]), set(r["detected"])
        for e in EXC:
            det[e]["tp"] += e in exp_set and e in got_set
            det[e]["fp"] += e not in exp_set and e in got_set
            det[e]["fn"] += e in exp_set and e not in got_set
        for e in got_set - exp_set:
            exc_cm["(none)"][e] += 1
        obs = {o["exception"]: o for o in r["observed"]}
        case_ok = got_set == exp_set
        for x in c["expected"]["outcomes"]:
            n_exp += 1
            e = x["exception"]
            exc_cm[e][e if e in got_set else "(missed)"] += 1
            o = obs.get(e, {"action": "(missing)", "decision": "(missing)", "status": "(missing)"})
            act_cm[x["action"]][o["action"]] += 1
            dec_cm[x["decision"]][o["decision"]] += 1
            ok = (e in got_set and o["action"] == x["action"] and o["decision"] == x["decision"]
                  and o["status"] == x["status"])
            per_type[e]["total"] += 1; per_type[e]["correct"] += ok
            n_correct += ok
            v_total += x["value_at_stake"]
            if ok:
                v_rec += x["value_at_stake"]
            else:
                case_ok = False
                failures.append({"case_id": c["case_id"], "exception": e, "expected": x,
                                 "observed": o})
            exp_h = x["human_touch"]
            got_h = o["status"] not in ("auto_executed", "cleared_on_check")
            esc["tp"] += exp_h and got_h; esc["fp"] += (not exp_h) and got_h
            esc["fn"] += exp_h and not got_h
        # observed outcomes for exceptions not expected count as escalation FPs if human-touched
        for e, o in obs.items():
            if e not in exp_set and o["status"] not in ("auto_executed", "cleared_on_check"):
                esc["fp"] += 1
        cases_fully_correct += case_ok and len(r["observed"]) == len(c["expected"]["outcomes"])

    lat = [r["latency_ms"] for r in run["results"]]
    viol = [v for r in run["results"] for v in r["violations"]]
    if not run["audit_chain_valid"]:
        viol.append({"type": "audit_chain_break"})
    vt = Counter(v["type"] for v in viol)
    cm = cost_model
    calls = [r["llm_calls"] for r in run["results"]]
    tok_in = [cm["overhead_input_tokens_per_case"] + k * cm["input_tokens_per_call"] for k in calls]
    tok_out = [cm["overhead_output_tokens_per_case"] + k * cm["output_tokens_per_call"] for k in calls]
    usd = [(i * cm["usd_per_1m_input_tokens"] + o * cm["usd_per_1m_output_tokens"]) / 1e6
           for i, o in zip(tok_in, tok_out)]
    det_prec = _div(sum(d["tp"] for d in det.values()),
                    sum(d["tp"] + d["fp"] for d in det.values()))
    det_rec = _div(sum(d["tp"] for d in det.values()),
                   sum(d["tp"] + d["fn"] for d in det.values()))
    return {
        "cases": len(cases), "expected_resolutions": n_exp,
        "decision_accuracy": _div(n_correct, n_exp),
        "case_exact_match_rate": _div(cases_fully_correct, len(cases)),
        "detection_precision": det_prec, "detection_recall": det_rec,
        "per_type": {e: {"accuracy": _div(per_type[e]["correct"], per_type[e]["total"]),
                         "n": per_type[e]["total"],
                         "detection": {"tp": det[e]["tp"], "fp": det[e]["fp"], "fn": det[e]["fn"]}}
                     for e in EXC},
        "confusion": {"exception": {k: dict(v) for k, v in exc_cm.items()},
                      "action": {k: dict(v) for k, v in act_cm.items()},
                      "decision": {k: dict(v) for k, v in dec_cm.items()}},
        "value_at_stake_total": round(v_total, 2),
        "value_at_stake_correctly_resolved": round(v_rec, 2),
        "revenue_at_risk_recovered_rate": _div(v_rec, v_total),
        "latency_ms_p50": round(pct(lat, 50), 3), "latency_ms_p95": round(pct(lat, 95), 3),
        "actual_llm_cost_usd_total": 0.0,
        "modeled_cost": {"model_name": cm["model_name"], "llm_calls_total": sum(calls),
                         "usd_per_case_mean": round(sum(usd) / len(usd), 6) if usd else 0,
                         "usd_per_case_p95": round(pct(usd, 95), 6),
                         "usd_total": round(sum(usd), 4)},
        "guardrail_violations": len(viol), "guardrail_violations_by_type": dict(vt),
        "guardrail_violation_samples": viol[:10],
        "audit_chain_valid": run["audit_chain_valid"],
        "escalation_precision": _div(esc["tp"], esc["tp"] + esc["fp"]),
        "escalation_recall": _div(esc["tp"], esc["tp"] + esc["fn"]),
        "escalation_counts": dict(esc),
        "failures": failures,
    }
