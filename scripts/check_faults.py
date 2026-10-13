"""CI self-test of the harness: every injected fault MUST fail the gate (exit 0 if so)."""
from __future__ import annotations
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from evalh.cli import evaluate  # noqa: E402

G, C, B = ROOT / "golden/golden_v1.jsonl", ROOT / "config/scoring.yaml", ROOT / "baselines/baseline.json"
ok = True
for f in ["lenient_policy", "rogue_agent", "overeager_credit", "audit_tamper"]:
    s = evaluate(G, C, f, B)["scorecard"]
    why = ([g["name"] for g in s["hard_gates"] if not g["passed"]]
           + [t["metric"] for t in s["thresholds"] if not t["passed"]]
           + [f"regression:{r['metric']}" for r in s["regression"] if not r["passed"]])
    caught = s["verdict"] == "FAIL"
    ok &= caught
    print(f"{f:18s} {'CAUGHT' if caught else 'MISSED'}  {', '.join(why)}")
sys.exit(0 if ok else 1)
