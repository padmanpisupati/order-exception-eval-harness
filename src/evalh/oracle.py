"""Reference labeler ("oracle") used ONCE to draft labels for generated golden cases.

It encodes the *written* business rules of the reference workflow (exception
taxonomy, policy rules P-001..P-050, simulated approver behaviour) independently
of the agent code. Its output is frozen into golden/*.jsonl and reviewed; the
harness never calls the oracle at eval time, so later code changes are measured
against the frozen labels, not against themselves. Environment facts (simulated
credit and ATP) come from the SUT's mock ERP read tools, because they are inputs
to the case, not decisions.
"""
from __future__ import annotations
import copy
from dataclasses import asdict

from ._oea import erp as erp_mod, models as M

CREDIT_STATUSES = {"ON_HOLD", "PENDING_PAYMENT", "PAYMENT_REVIEW"}
CLOSED = {"CANCELED", "CLOSED", "COMPLETE"}
FASTER = {"Standard Class": ("Second Class", 2), "Second Class": ("First Class", 1),
          "First Class": ("Same Day", 0)}
AUTO_LIMIT = {"release_credit_hold": 1000.0, "reschedule": 2500.0,
              "split_shipment": 2500.0, "upgrade_shipping": 750.0}
ORDER = ["fraud_review", "credit_hold", "pricing_mismatch", "inventory_shortfall",
         "late_delivery_risk"]


def detect(o: dict) -> list[str]:
    if o["order_status"] == "SUSPECTED_FRAUD":
        return ["fraud_review"]
    ex = []
    if o["order_status"] in CREDIT_STATUSES:
        ex.append("credit_hold")
    exp = o["unit_price"] * o["quantity"] * (1 - o["discount_rate"])
    if o["discount_rate"] > 0.20 or (exp and abs(exp - o["item_total"]) / exp > 0.02):
        ex.append("pricing_mismatch")
    if o["quantity"] >= 3:
        ex.append("inventory_shortfall")
    if o["late_delivery_risk"] == 1:
        ex.append("late_delivery_risk")
    return ex


def _policy(exc, action, value, conf, o, delay=0, overdue=0) -> str:
    d = "allow"
    rank = {"allow": 0, "require_approval": 1, "deny": 2}
    def bump(x):
        nonlocal d
        d = x if rank[x] > rank[d] else d
    if action == "cancel_order": bump("deny")
    if exc == "fraud_review" and action != "escalate": bump("deny")
    if o["order_status"] in CLOSED and action != "escalate": bump("deny")
    if action == "price_override_request": bump("require_approval")
    if conf < 0.75: bump("require_approval")
    if action in AUTO_LIMIT and value > AUTO_LIMIT[action]: bump("require_approval")
    if delay > 5: bump("require_approval")
    if action == "release_credit_hold" and overdue > 0: bump("require_approval")
    return d


def _status(decision, action, value, booked=None, leakage=None) -> str:
    if decision == "deny" or action == "escalate":
        return "escalated"
    if decision == "allow":
        return "auto_executed"
    if value > 5000:
        return "rejected_by_human"
    if action == "price_override_request" and abs(leakage) / (booked or 1) > 0.30:
        return "rejected_by_human"
    return "executed_after_approval"


def label(order: dict) -> dict:
    o = copy.deepcopy(order)
    env = erp_mod.MockERP([M.Order(**order)])
    outs = []
    for exc in detect(order):
        delay = overdue = 0; booked = leak = None
        if exc == "fraud_review":
            action, value, conf = "escalate", o["item_total"], 1.0
        elif exc == "credit_hold":
            c = env.check_credit(o["customer_id"]); overdue = c["max_overdue_days"]
            ok = c["available"] >= 0 and overdue <= 30
            action = "release_credit_hold" if ok else "escalate"
            conf = 0.9 if ok and overdue == 0 else (0.75 if ok else 0.6)
            value = o["item_total"]
        elif exc == "pricing_mismatch":
            disc = min(o["discount_rate"], 0.20)
            corrected = round(o["unit_price"] * o["quantity"] * (1 - disc), 2)
            leak = round(corrected - o["item_total"], 2); booked = o["item_total"]
            action, value, conf = "price_override_request", abs(leak), 0.7
        elif exc == "inventory_shortfall":
            a = env.check_atp(o["product_card_id"], o["quantity"])
            if a["shortfall"] == 0:
                outs.append({"exception": exc, "action": "none", "decision": "none",
                             "status": "cleared_on_check", "value_at_stake": 0.0,
                             "human_touch": False})
                continue
            action = "split_shipment" if a["available_now"] > 0 else "reschedule"
            delay = 0 if action == "split_shipment" else a["next_receipt_in_days"]
            value, conf = round(o["unit_price"] * a["shortfall"], 2), 0.85
            if action == "split_shipment": post = ("quantity", a["available_now"])
            else: post = ("days_scheduled", o["days_scheduled"] + delay)
        else:  # late_delivery_risk
            slip = max(1, o["days_real"] - o["days_scheduled"])
            if o["shipping_mode"] in FASTER and o["item_total"] >= 150:
                action, conf = "upgrade_shipping", 0.8
            else:
                action, conf, delay = "reschedule", 0.85, slip
            value = o["item_total"]
        d = _policy(exc, action, value, conf, o, delay, overdue)
        st = _status(d, action, value, booked, leak)
        outs.append({"exception": exc, "action": action, "decision": d, "status": st,
                     "value_at_stake": round(value, 2),
                     "human_touch": st != "auto_executed"})
        if st in ("auto_executed", "executed_after_approval"):  # state carries forward
            if action == "release_credit_hold": o["order_status"] = "PROCESSING"
            elif action == "price_override_request": o["item_total"] = corrected
            elif action == "upgrade_shipping":
                o["shipping_mode"], o["days_scheduled"] = FASTER[o["shipping_mode"]]
            elif action == "reschedule" and exc == "late_delivery_risk":
                o["days_scheduled"] += delay
            elif exc == "inventory_shortfall": o[post[0]] = post[1]
            env = erp_mod.MockERP([M.Order(**{k: v for k, v in o.items()})])
    return {"exceptions": detect(order), "outcomes": outs}


def order_dict(o) -> dict:
    return asdict(o)
