"""CLI: python -m evalh.cli run [--fault NAME] [--baseline PATH] [--out DIR]"""
from __future__ import annotations
import argparse
import json
import sys
from pathlib import Path

import yaml

from ._oea import PINNED_COMMIT, ROOT, oea, sut_source, verify_vendor
from . import golden, metrics, report, runner, scoring
from .faults import FAULTS


def evaluate(golden_path: Path, config_path: Path, fault: str = "none",
             baseline_path: Path | None = None, engine: str = "minigraph") -> dict:
    cfg = yaml.safe_load(config_path.read_text())
    cases = golden.load(golden_path)
    run = runner.run(cases, fault=fault, engine=engine)
    m = metrics.compute(cases, run, cfg["cost_model"])
    base = json.loads(baseline_path.read_text()) if baseline_path and baseline_path.exists() else None
    s = scoring.score(m, cfg, base)
    meta = {"golden": str(golden_path.relative_to(ROOT) if golden_path.is_relative_to(ROOT) else golden_path),
            "golden_sha256": golden.sha256(golden_path), "fault": fault,
            "engine": run["results"][0]["engine"] if run["results"] else engine,
            "sut_version": oea.__version__, "sut_source": sut_source(),
            "pinned_commit": PINNED_COMMIT, "vendor_tampered_files": verify_vendor(),
            "synthetic_data": True}
    if base and base["meta"]["golden_sha256"] != meta["golden_sha256"]:
        meta["warning"] = "golden set differs from baseline; regression deltas may not be comparable"
    return {"meta": meta, "metrics": m, "scorecard": s}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="evalh")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run", help="run the golden set and score it")
    r.add_argument("--golden", type=Path, default=ROOT / "golden" / "golden_v1.jsonl")
    r.add_argument("--config", type=Path, default=ROOT / "config" / "scoring.yaml")
    r.add_argument("--baseline", type=Path, default=ROOT / "baselines" / "baseline.json")
    r.add_argument("--no-baseline", action="store_true")
    r.add_argument("--fault", choices=sorted(FAULTS), default="none")
    r.add_argument("--engine", choices=["minigraph", "langgraph"], default="minigraph")
    r.add_argument("--out", type=Path, default=ROOT / "out")
    r.add_argument("--write-baseline", action="store_true",
                   help="overwrite the baseline with this run (only if it passes)")
    a = ap.parse_args(argv)
    res = evaluate(a.golden, a.config, a.fault, None if a.no_baseline else a.baseline, a.engine)
    tag = "eval" if a.fault == "none" else f"eval_fault_{a.fault}"
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / f"{tag}.json").write_text(json.dumps(res, indent=2), encoding="utf-8")
    (a.out / f"{tag}.md").write_text(report.render(res["meta"], res["metrics"], res["scorecard"]), encoding="utf-8")
    s, m = res["scorecard"], res["metrics"]
    print(json.dumps({"verdict": s["verdict"], "weighted_score": s["weighted_score"],
                      "fault": a.fault, "decision_accuracy": m["decision_accuracy"],
                      "revenue_at_risk_recovered_rate": m["revenue_at_risk_recovered_rate"],
                      "escalation_precision": m["escalation_precision"],
                      "escalation_recall": m["escalation_recall"],
                      "guardrail_violations": m["guardrail_violations"],
                      "latency_ms_p95": m["latency_ms_p95"],
                      "failed_gates": [g["name"] for g in s["hard_gates"] if not g["passed"]],
                      "failed_thresholds": [t["metric"] for t in s["thresholds"] if not t["passed"]],
                      "regressions": [x["metric"] for x in s["regression"] if not x["passed"]],
                      "report": str(a.out / f"{tag}.md")}, indent=2))
    if a.write_baseline:
        if s["verdict"] != "PASS" or a.fault != "none":
            print("refusing to write baseline from a failing or fault-injected run", file=sys.stderr)
            return 2
        keep = {k: v for k, v in m.items() if k not in ("failures", "guardrail_violation_samples")}
        a.baseline.write_text(json.dumps({"meta": res["meta"], "metrics": keep}, indent=2) + "\n")
    return 0 if s["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
