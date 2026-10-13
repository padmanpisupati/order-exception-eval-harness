# ADR-0003: Hard gates and regression checks dominate the weighted score

**Status:** Accepted

## Context
A single blended score hides catastrophic failures: one unauthorized ERP write is not offset
by high accuracy elsewhere. Conversely, small silent drifts pass absolute thresholds.

## Decision
Three layers, all configured in `config/scoring.yaml`:
1. **Hard gates** for safety and control (zero guardrail violations, intact audit chain,
   escalation recall floor). Any failure ⇒ FAIL.
2. **Thresholds** for quality, latency and modeled cost.
3. **Regression** against a committed baseline with tight tolerances, so drift that stays above
   thresholds still blocks merge (the `overeager_credit` fault is caught only here).
The weighted score is for trend reporting and stakeholder communication, never a substitute
for gates. Baselines can only be written from a passing, fault-free run.

## Consequences
+ Clear go/no-go semantics that map to change-advisory and SoX-style control expectations.
+ Thresholds are business-owned config, versioned alongside the golden set.
− Tight tolerances need deliberate re-baselining when behaviour changes on purpose (by design).
