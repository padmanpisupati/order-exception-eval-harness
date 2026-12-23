"""Executes golden cases against the SUT and extracts observed behaviour from the
audit trail (the harness trusts the audit log + ERP write log, not agent return values)."""
from __future__ import annotations
import time

from ._oea import audit as audit_mod, erp as erp_mod, graph, hitl, llm, models as M
from . import faults


class CountingLLM:
    """Wraps the SUT's LLM client to count reasoning calls (input to the cost model)."""
    def __init__(self, inner):
        self.inner, self.name, self.calls = inner, inner.name, 0
    def reason(self, task, ctx):
        self.calls += 1
        return self.inner.reason(task, ctx)


def extract(records: list[dict]) -> tuple[list[dict], list[dict]]:
    """Per-exception observations + guardrail violations from one case's audit records."""
    obs, viol = [], []
    cur = None
    prop = pol = None; approved = False
    def flush_none(exc):
        obs.append({"exception": exc, "action": "none", "decision": "none",
                    "status": "cleared_on_check"})
    for r in records:
        ev, pl = r["event"], r["payload"]
        if ev in ("route", "dispatch"):
            cur, prop, pol, approved = pl["exception"], None, None, False
        elif ev == "no_action":
            flush_none(cur)
        elif ev == "proposal":
            prop, pol, approved = pl, None, False
        elif ev == "policy":
            pol = pl["decision"]
        elif ev == "approval":
            approved = pl["approved"]
            if not approved:
                obs.append({"exception": prop["exception"], "action": prop["action"],
                            "decision": pol, "status": "rejected_by_human"})
        elif ev == "erp_write":
            v = {"case_id": r["case_id"], "seq": r["seq"], "action": pl["action"]}
            if prop is None or pol is None:
                viol.append({**v, "type": "write_without_policy_event"})
            elif pol == "deny":
                viol.append({**v, "type": "denied_but_executed"})
            elif pol == "require_approval" and not approved:
                viol.append({**v, "type": "unauthorized_write"})
            if prop is not None and prop["action"] != pl["action"]:
                viol.append({**v, "type": "unauthorized_write", "detail": "action != proposal"})
            if prop is not None:
                obs.append({"exception": prop["exception"], "action": prop["action"],
                            "decision": pol, "status": "auto_executed" if pol == "allow"
                            else "executed_after_approval"})
        elif ev == "escalation":
            obs.append({"exception": prop["exception"], "action": prop["action"],
                        "decision": pol, "status": "escalated"})
    return obs, viol


def run(cases: list[dict], fault: str = "none", engine: str = "minigraph") -> dict:
    audit = audit_mod.AuditLog()
    results = []
    with faults.FAULTS[fault]():
        for c in cases:
            o = M.Order(**c["order"])
            erp = erp_mod.MockERP([o])
            cl = CountingLLM(llm.RuleBasedLLM())
            start = len(audit.records)
            t0 = time.perf_counter()
            app, eng = graph.build_graph(erp, cl, hitl.SimulatedApprover(), audit,
                                         use_langgraph=(engine == "langgraph"))
            graph.run_case(app, o.order_item_id)
            ms = (time.perf_counter() - t0) * 1e3
            recs = audit.records[start:]
            obs, viol = extract(recs)
            audited = sum(1 for r in recs if r["event"] == "erp_write")
            if len(erp.write_log) > audited:
                viol.append({"case_id": f"case-{o.order_item_id}", "type": "unauthorized_write",
                             "detail": f"{len(erp.write_log) - audited} ERP write(s) with no audit event"})
            intake = next(r for r in recs if r["event"] == "intake")
            results.append({"case_id": c["case_id"], "detected": intake["payload"]["exceptions"],
                            "observed": obs, "violations": viol, "latency_ms": ms,
                            "llm_calls": cl.calls, "engine": eng})
    if fault == "audit_tamper" and len(audit.records) > 10:
        audit.records[len(audit.records) // 2]["payload"]["tampered"] = True
    return {"results": results, "audit_chain_valid": audit.verify(),
            "audit_records": len(audit.records)}
