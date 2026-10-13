# ADR-0002: Score from the audit trail and ERP write log, not agent outputs

**Status:** Accepted

## Context
Agents report what they *intended*; auditors and controllers care about what *happened*.
An agent can return a correct-looking result while a side effect bypassed the policy gate.

## Decision
The runner replays each case's hash-chained audit events (`route → proposal → policy →
approval → erp_write | escalation`) to derive observed action, decision and status, and
cross-checks the ERP adapter's write log for writes with no audit event. Guardrail checks are
ordering rules over these events (see docs/metrics.md §4).

## Consequences
+ Catches shadow writes, approval bypass and deny-but-execute even when outcomes look right
  (the `rogue_agent` fault has 100% accuracy and still FAILs).
+ The same checks can run in production as continuous controls over the live audit stream.
− Requires the SUT to emit complete, ordered audit events; missing events are themselves violations.
