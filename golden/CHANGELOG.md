# Golden set changelog

## v1 (2026-10)
- 205 generated cases: open orders from the DataCo-schema synthetic generator (`oea.data.generate_synthetic`, n=400, seed=2026; non-open statuses dropped).
- 24 hand-crafted edge cases (`edge-01`..`edge-24`): fraud, policy deny on closed/canceled orders, auto-limit and delay boundaries (exact and +0.01), price-tolerance boundary, overdue credit, approver rejections, multi-exception orders, cleared-on-check, clean true negatives.
- 395 labeled resolutions total. Labels drafted by `src/evalh/oracle.py` from the written policy, then reviewed and frozen.

Rules: never edit a released version in place. Changing labels or cases => new file `golden_v2.jsonl`, new entry here, and a re-baselined `baselines/baseline.json` in the same PR.
