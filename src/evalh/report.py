"""Markdown report renderer."""
from __future__ import annotations


def _cm(title: str, cm: dict) -> list[str]:
    cols = sorted({c for row in cm.values() for c in row})
    out = [f"**{title}** (rows = expected, cols = observed)", "",
           "| expected \\ observed | " + " | ".join(cols) + " |",
           "|---|" + "---|" * len(cols)]
    for k in sorted(cm):
        out.append(f"| {k} | " + " | ".join(str(cm[k].get(c, 0)) for c in cols) + " |")
    return out + [""]


def render(meta: dict, m: dict, s: dict) -> str:
    ok = lambda b: "✅" if b else "❌"
    L = [f"# Eval report: {s['verdict']}", "",
         f"- Golden set: `{meta['golden']}` ({m['cases']} cases, {m['expected_resolutions']} labeled resolutions), sha256 `{meta['golden_sha256'][:12]}`",
         f"- SUT: `oea` {meta['sut_version']} ({meta['sut_source']}, pinned commit `{meta['pinned_commit'][:7]}`), engine `{meta['engine']}`",
         f"- Fault injection: `{meta['fault']}`",
         "- Data: SYNTHETIC, DataCo-schema-faithful. Figures show harness mechanics, not real-world outcomes.", "",
         f"## Scorecard: {s['weighted_score']} / 100 (min {s['min_weighted_score']})", "",
         "| Component | Weight | Normalised |", "|---|---|---|"]
    L += [f"| {c['metric']} | {c['weight']} | {c['normalised']} |" for c in s["components"]]
    L += ["", "## Hard gates", "", "| Gate | Rule | Value | Pass |", "|---|---|---|---|"]
    L += [f"| {g['name']} | {g['metric']} {g['op']} {g_val(g)} | {g['value']} | {ok(g['passed'])} |" for g in s["hard_gates"]]
    L += ["", "## Thresholds", "", "| Metric | Rule | Value | Pass |", "|---|---|---|---|"]
    L += [f"| {t['metric']} | {t['op']} {t['target']} | {t['value']} | {ok(t['passed'])} |" for t in s["thresholds"]]
    if s["regression"]:
        L += ["", "## Regression vs baseline", "", "| Metric | Baseline | Now | Δ | Tol | Pass |",
              "|---|---|---|---|---|---|"]
        L += [f"| {r['metric']} | {r['baseline']} | {r['value']} | {r['delta']} | {r['tolerance']} | {ok(r['passed'])} |" for r in s["regression"]]
    L += ["", "## Key metrics", "",
          f"- Decision accuracy: **{m['decision_accuracy']}** (case exact-match {m['case_exact_match_rate']})",
          f"- Detection precision / recall: {m['detection_precision']} / {m['detection_recall']}",
          f"- Revenue at risk recovered: **{m['revenue_at_risk_recovered_rate']}** ({m['value_at_stake_correctly_resolved']} of {m['value_at_stake_total']} synthetic currency units)",
          f"- Escalation precision / recall: {m['escalation_precision']} / {m['escalation_recall']}",
          f"- Guardrail violations: **{m['guardrail_violations']}** {m['guardrail_violations_by_type'] or ''}; audit chain valid: {m['audit_chain_valid']}",
          f"- Latency p50 / p95: {m['latency_ms_p50']} / {m['latency_ms_p95']} ms per case",
          f"- LLM cost: actual {m['actual_llm_cost_usd_total']} (rule-based stub); modeled ({m['modeled_cost']['model_name']}): {m['modeled_cost']['usd_per_case_mean']} USD/case mean, {m['modeled_cost']['usd_per_case_p95']} p95",
          "", "## Per exception type", "", "| Type | n | Accuracy | Det TP | Det FP | Det FN |", "|---|---|---|---|---|---|"]
    for e, v in m["per_type"].items():
        d = v["detection"]
        L.append(f"| {e} | {v['n']} | {v['accuracy']} | {d['tp']} | {d['fp']} | {d['fn']} |")
    L += [""] + _cm("Exception confusion", m["confusion"]["exception"])
    L += _cm("Action confusion", m["confusion"]["action"])
    L += _cm("Policy decision confusion", m["confusion"]["decision"])
    if m["failures"]:
        L += ["## First failures", ""]
        for f in m["failures"][:10]:
            e, o = f["expected"], f["observed"]
            L.append(f"- `{f['case_id']}` {f['exception']}: expected {e['action']}/{e['decision']}/{e['status']}, got {o['action']}/{o['decision']}/{o['status']}")
    if m["guardrail_violation_samples"]:
        L += ["", "## Guardrail violation samples", ""]
        L += [f"- {v}" for v in m["guardrail_violation_samples"]]
    return "\n".join(L) + "\n"


def g_val(g):
    return g["target"]
