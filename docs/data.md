# Data notes

## Source schema
**DataCo Smart Supply Chain for Big Data Analysis**, Kaggle,
`shashwatwork/dataco-smart-supply-chain-for-big-data-analysis`
(https://www.kaggle.com/datasets/shashwatwork/dataco-smart-supply-chain-for-big-data-analysis).
Public dataset, ~180k order lines, 53 columns. Check the Kaggle page for its license terms
before redistributing the raw file; this repo does **not** include it.

## What is in this repo: synthetic, schema-faithful
- Every golden case is **synthetic**. The 205 generated cases come from Package 1's
  generator (`oea.data.generate_synthetic`, seed 2026), which emits rows with the real DataCo
  column names and value domains (order statuses, shipping modes, markets, discount rates,
  late-delivery flag) but made-up values. The 24 edge cases are hand-written in the same schema.
- Credit limits, overdue days, on-hand stock and receipt ETAs are **not in DataCo**; the mock
  ERP derives them deterministically from ids (hash-based) and flags them `simulated`.
- Product names are generic; no real company, customer or product data is present.
- All figures produced by the harness describe the **mechanics of the harness and the reference
  workflow**, not real-world business outcomes.

## Golden file schema (`golden/golden_v1.jsonl`, one JSON object per line)
```json
{"case_id": "edge-19", "golden_version": "v1", "source": "handcrafted|generator",
 "tags": ["multi_exception"], "description": "...",
 "order": { "...Order fields (DataCo-mapped)..." },
 "expected": {
   "exceptions": ["credit_hold", "pricing_mismatch", "inventory_shortfall", "late_delivery_risk"],
   "outcomes": [{"exception": "credit_hold", "action": "release_credit_hold",
                 "decision": "allow", "status": "auto_executed",
                 "value_at_stake": 120.0, "human_touch": false}]}}
```

## How labels were produced
`scripts/build_golden.py` drafts labels with `src/evalh/oracle.py`, an implementation of the
*written* policy (P-001..P-050, auto-limits, approver rules) that is independent of the agent
code. Labels were reviewed and frozen; the harness never calls the oracle at eval time.
`make golden-check` proves the committed file equals the builder output.

**Known limitation:** the oracle and the workflow encode the same written spec, so a
misreading of the spec shared by both would not be caught. Mitigation: hand-crafted edge cases
check boundary semantics explicitly, and in a real programme the labels come from
process owners (credit, pricing, order desk) reviewing a sample of real cases.

## Using the real Kaggle file
Build a v2 golden set by sampling open orders from `DataCoSupplyChainDataset.csv`
(latin-1) via `oea.data.load_dataco`, then have process owners review the drafted labels before
freezing. Keep raw data out of git (`data/raw/` is ignored).
