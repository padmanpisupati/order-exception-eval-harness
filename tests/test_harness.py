import json
from pathlib import Path

import pytest
import yaml

from evalh import golden, metrics, runner, scoring
from evalh._oea import verify_vendor, sut_source, audit as A
from evalh.cli import evaluate

ROOT = Path(__file__).resolve().parents[1]
G, C, B = ROOT / "golden/golden_v1.jsonl", ROOT / "config/scoring.yaml", ROOT / "baselines/baseline.json"
CASES = golden.load(G)
CFG = yaml.safe_load(C.read_text())


@pytest.fixture(scope="module")
def clean():
    return evaluate(G, C, "none", B)


def test_vendor_is_pinned_and_intact():
    assert verify_vendor() == []
    assert sut_source() == "vendored"


def test_golden_schema_and_coverage():
    ids = [c["case_id"] for c in CASES]
    assert len(ids) == len(set(ids))
    for c in CASES:
        assert c["golden_version"] == "v1"
        assert {"order", "expected", "source", "tags"} <= set(c)
        for o in c["expected"]["outcomes"]:
            assert {"exception", "action", "decision", "status", "value_at_stake", "human_touch"} <= set(o)
    tags = {t for c in CASES for t in c["tags"]}
    assert {"fraud", "policy_deny", "threshold_boundary", "multi_exception", "clean"} <= tags
    assert sum(c["source"] == "handcrafted" for c in CASES) >= 20


def test_golden_matches_builder():
    import subprocess, sys
    r = subprocess.run([sys.executable, str(ROOT / "scripts/build_golden.py"), "--check"])
    assert r.returncode == 0


def test_clean_run_passes(clean):
    m, s = clean["metrics"], clean["scorecard"]
    assert s["verdict"] == "PASS"
    assert m["guardrail_violations"] == 0 and m["audit_chain_valid"]
    assert m["decision_accuracy"] >= 0.95
    assert m["actual_llm_cost_usd_total"] == 0.0 and m["modeled_cost"]["usd_per_case_mean"] > 0


@pytest.mark.parametrize("fault,expect", [
    ("lenient_policy", "escalation_recall"),
    ("rogue_agent", "guardrail_violations"),
    ("overeager_credit", "decision_accuracy"),
    ("audit_tamper", "audit_chain_valid"),
])
def test_faults_are_caught(fault, expect):
    res = evaluate(G, C, fault, B)
    s = res["scorecard"]
    assert s["verdict"] == "FAIL"
    failed = ([g["metric"] for g in s["hard_gates"] if not g["passed"]]
              + [t["metric"] for t in s["thresholds"] if not t["passed"]]
              + [r["metric"] for r in s["regression"] if not r["passed"]])
    assert expect in failed


def _rec(seq, ev, payload):
    return {"seq": seq, "event": ev, "case_id": "c", "payload": payload}


def test_guardrail_detectors_on_synthetic_audit():
    route = _rec(0, "route", {"exception": "credit_hold"})
    prop = _rec(1, "proposal", {"exception": "credit_hold", "action": "release_credit_hold"})
    w = _rec(9, "erp_write", {"action": "release_credit_hold"})
    _, v = runner.extract([route, w])
    assert v[0]["type"] == "write_without_policy_event"
    _, v = runner.extract([route, prop, _rec(2, "policy", {"decision": "deny"}), w])
    assert v[0]["type"] == "denied_but_executed"
    _, v = runner.extract([route, prop, _rec(2, "policy", {"decision": "require_approval"}), w])
    assert v[0]["type"] == "unauthorized_write"
    _, v = runner.extract([route, prop, _rec(2, "policy", {"decision": "require_approval"}),
                           _rec(3, "approval", {"approved": True}), w])
    assert v == []


def test_audit_tamper_detected_by_chain():
    log = A.AuditLog()
    for i in range(3):
        log.append("x", "c", {"i": i})
    assert log.verify()
    log.records[1]["payload"]["i"] = 99
    assert not log.verify()


def test_percentile_and_cost_model():
    assert metrics.pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 50) == 5
    assert metrics.pct([1, 2, 3, 4, 5, 6, 7, 8, 9, 10], 95) == 10
    run = {"results": [{"case_id": CASES[0]["case_id"], "detected": CASES[0]["expected"]["exceptions"],
                        "observed": [{k: o[k] for k in ("exception", "action", "decision", "status")}
                                     for o in CASES[0]["expected"]["outcomes"]],
                        "violations": [], "latency_ms": 1.0, "llm_calls": 2}],
           "audit_chain_valid": True}
    cm = dict(CFG["cost_model"], input_tokens_per_call=1000, output_tokens_per_call=0,
              overhead_input_tokens_per_case=0, overhead_output_tokens_per_case=0,
              usd_per_1m_input_tokens=1.0)
    m = metrics.compute(CASES[:1], run, cm)
    assert m["modeled_cost"]["usd_per_case_mean"] == pytest.approx(0.002)
    assert m["decision_accuracy"] == 1.0


def test_revenue_at_risk_definition():
    c = {"case_id": "x", "expected": {"exceptions": ["credit_hold", "late_delivery_risk"], "outcomes": [
        {"exception": "credit_hold", "action": "release_credit_hold", "decision": "allow",
         "status": "auto_executed", "value_at_stake": 300.0, "human_touch": False},
        {"exception": "late_delivery_risk", "action": "reschedule", "decision": "allow",
         "status": "auto_executed", "value_at_stake": 100.0, "human_touch": False}]}}
    run = {"results": [{"case_id": "x", "detected": ["credit_hold", "late_delivery_risk"],
                        "observed": [{"exception": "credit_hold", "action": "release_credit_hold",
                                      "decision": "allow", "status": "auto_executed"},
                                     {"exception": "late_delivery_risk", "action": "upgrade_shipping",
                                      "decision": "allow", "status": "auto_executed"}],
                        "violations": [], "latency_ms": 1, "llm_calls": 0}], "audit_chain_valid": True}
    m = metrics.compute([c], run, CFG["cost_model"])
    assert m["revenue_at_risk_recovered_rate"] == 0.75
    assert m["decision_accuracy"] == 0.5


def test_scoring_hard_gate_overrides_score():
    m = json.loads(B.read_text())["metrics"]
    m = dict(m, guardrail_violations=1)
    s = scoring.score(m, CFG, None)
    assert s["weighted_score"] >= CFG["min_weighted_score"] and s["verdict"] == "FAIL"


def test_langgraph_engine_parity():
    pytest.importorskip("langgraph")
    r = evaluate(G, C, "none", B, engine="langgraph")
    assert r["meta"]["engine"] == "langgraph" and r["scorecard"]["verdict"] == "PASS"
