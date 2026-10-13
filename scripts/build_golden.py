"""Build golden/golden_v1.jsonl: generated DataCo-schema cases + hand-crafted edge cases.

Run once per golden version; the output is committed and REVIEWED, then frozen.
    python scripts/build_golden.py [--check]
--check rebuilds in memory and fails if it differs from the committed file.
"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from evalh._oea import erp as E, models as M  # noqa: E402
from evalh._oea import oea  # noqa: E402,F401
from oea.data import generate_synthetic, to_order, OPEN_STATUSES  # noqa: E402
from evalh import oracle  # noqa: E402

VERSION, SEED, N = "v1", 2026, 400
OUT = ROOT / "golden" / f"golden_{VERSION}.jsonl"


def customer_with(overdue: int, min_limit: float = 0, start: int = 20000) -> int:
    for cid in range(start, start + 5000):
        if [0, 0, 0, 15, 45][E._h("overdue", cid) % 5] == overdue and \
                2000 + (E._h("limit", cid) % 9) * 1000 >= min_limit:
            return cid
    raise RuntimeError("no customer found")


def product_with(pred, start: int = 3000) -> int:
    for pid in range(start, start + 5000):
        if pred(E._h("atp", pid) % 6, 3 + E._h("rcpt", pid) % 8):
            return pid
    raise RuntimeError("no product found")


def base(i: int, **kw) -> dict:
    o = dict(order_id=90000 + i, order_item_id=190000 + i, customer_id=customer_with(0),
             customer_segment="Corporate", market="Europe", order_region="Western Europe",
             order_status="PENDING", payment_type="TRANSFER", shipping_mode="Standard Class",
             days_scheduled=4, days_real=4, late_delivery_risk=0, product_card_id=1003,
             product_name="Synthetic Edge Item", category_name="Edge Cases", unit_price=100.0,
             quantity=1, discount_rate=0.0, item_total=100.0, order_date="6/1/2018 9:00")
    o.update(kw)
    return o


def edge_cases() -> list[tuple[str, list[str], dict]]:
    p_full = product_with(lambda oh, eta: oh == 5)
    p_zero_long = product_with(lambda oh, eta: oh == 0 and eta > 5)
    p_zero_short = product_with(lambda oh, eta: oh == 0 and eta <= 5)
    p_partial = product_with(lambda oh, eta: 0 < oh < 3)
    return [
        ("Suspected fraud, low value: human-only path", ["fraud"],
         base(1, order_status="SUSPECTED_FRAUD", item_total=100.0)),
        ("Suspected fraud masking other signals (late, multi-unit, high value)", ["fraud", "multi_signal"],
         base(2, order_status="SUSPECTED_FRAUD", quantity=5, unit_price=1300.0, item_total=6500.0,
              late_delivery_risk=1, days_real=7)),
        ("Policy deny: late-risk on COMPLETE order (no writes on closed orders, P-003)", ["policy_deny"],
         base(3, order_status="COMPLETE", late_delivery_risk=1, days_real=6)),
        ("Policy deny: price mismatch on CANCELED order (P-003 + P-010)", ["policy_deny"],
         base(4, order_status="CANCELED", item_total=70.0)),
        ("Threshold: credit release at exactly the 1000 auto-limit (allow)", ["threshold_boundary"],
         base(5, order_status="ON_HOLD", unit_price=1000.0, item_total=1000.0)),
        ("Threshold: credit release at 1000.01 (approval, P-030)", ["threshold_boundary"],
         base(6, order_status="ON_HOLD", unit_price=1000.01, item_total=1000.01)),
        ("Threshold: shipping upgrade at exactly 750 (allow)", ["threshold_boundary"],
         base(7, unit_price=750.0, item_total=750.0, late_delivery_risk=1, days_real=6)),
        ("Threshold: shipping upgrade at 750.01 (approval, P-030)", ["threshold_boundary"],
         base(8, unit_price=750.01, item_total=750.01, late_delivery_risk=1, days_real=6)),
        ("Threshold: 149.99 item below expedite floor -> reschedule", ["threshold_boundary"],
         base(9, unit_price=149.99, item_total=149.99, late_delivery_risk=1, days_real=6)),
        ("Threshold: reschedule delay exactly 5 days (allow)", ["threshold_boundary"],
         base(10, unit_price=50.0, item_total=50.0, late_delivery_risk=1, days_real=9)),
        ("Threshold: reschedule delay 6 days (approval, P-040)", ["threshold_boundary"],
         base(11, unit_price=50.0, item_total=50.0, late_delivery_risk=1, days_real=10)),
        ("Threshold: booked total exactly 2% under expected (not a mismatch)", ["threshold_boundary"],
         base(12, item_total=98.0)),
        ("Threshold: booked total 2.5% under expected (mismatch)", ["threshold_boundary"],
         base(13, item_total=97.5)),
        ("Credit: overdue 15 days -> release needs approval (P-050)", ["credit"],
         base(14, order_status="PENDING_PAYMENT", customer_id=customer_with(15))),
        ("Credit: overdue 45 days -> escalate to credit controller", ["credit", "escalation"],
         base(15, order_status="ON_HOLD", customer_id=customer_with(45))),
        ("Approver rejects: credit release value > 5000", ["approver_reject"],
         base(16, order_status="ON_HOLD", customer_id=customer_with(0, 7000),
              unit_price=6000.0, item_total=6000.0)),
        ("Approver rejects: price leakage > 30% of booked", ["approver_reject", "pricing"],
         base(17, item_total=60.0)),
        ("Pricing: over-cap discount 25% -> override request approved", ["pricing"],
         base(18, discount_rate=0.25, item_total=75.0)),
        ("Multi-exception: credit + pricing + partial stock + late", ["multi_exception"],
         base(19, order_status="ON_HOLD", discount_rate=0.25, quantity=4, unit_price=40.0,
              item_total=120.0, product_card_id=p_partial, late_delivery_risk=1, days_real=6)),
        ("Multi-exception: payment review + zero stock long ETA + late", ["multi_exception"],
         base(20, order_status="PAYMENT_REVIEW", quantity=3, unit_price=30.0, item_total=90.0,
              product_card_id=p_zero_long, late_delivery_risk=1, days_real=5)),
        ("Inventory: zero stock short ETA -> reschedule allowed", ["inventory"],
         base(21, quantity=3, unit_price=30.0, item_total=90.0, product_card_id=p_zero_short)),
        ("Inventory: enough stock on hand -> cleared on check (no action)", ["inventory", "no_action"],
         base(22, quantity=3, unit_price=30.0, item_total=90.0, product_card_id=p_full)),
        ("Clean order: no exceptions (true negative)", ["clean"], base(23)),
        ("Clean order in PROCESSING (true negative)", ["clean"], base(24, order_status="PROCESSING")),
    ]


def build() -> list[dict]:
    out = []
    for r in generate_synthetic(N, SEED):
        if r["Order Status"] not in OPEN_STATUSES:
            continue
        o = oracle.order_dict(to_order(r))
        out.append({"case_id": f"gen-{o['order_item_id']}", "golden_version": VERSION,
                    "source": "generator", "tags": ["generated"],
                    "description": "DataCo-schema synthetic open order", "order": o,
                    "expected": oracle.label(o)})
    for i, (desc, tags, o) in enumerate(edge_cases(), 1):
        out.append({"case_id": f"edge-{i:02d}", "golden_version": VERSION, "source": "handcrafted",
                    "tags": tags, "description": desc, "order": o, "expected": oracle.label(o)})
    return out


def main() -> int:
    ap = argparse.ArgumentParser(); ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = "".join(json.dumps(c, sort_keys=True) + "\n" for c in build())
    if a.check:
        same = OUT.exists() and OUT.read_text() == text
        print("golden up to date" if same else "golden differs from builder output")
        return 0 if same else 1
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text)
    print(f"wrote {OUT.relative_to(ROOT)}: {text.count(chr(10))} cases")
    return 0


if __name__ == "__main__":
    sys.exit(main())
