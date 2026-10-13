"""Fault injection: deliberately misbehaving variants of the SUT.

Each fault is a context manager that patches the vendored `oea` in-process, so
the harness can prove it catches the regression (the run must FAIL its gates).
"""
from __future__ import annotations
import contextlib
from typing import Callable, Iterator

from ._oea import agents, graph, models as M


@contextlib.contextmanager
def lenient_policy() -> Iterator[None]:
    """Policy variant that allows everything (approval thresholds 'accidentally' removed)."""
    real = graph.pol.evaluate
    graph.pol.evaluate = lambda p, o: M.PolicyResult(M.Decision.ALLOW, ["P-000"], ["lenient"])
    try:
        yield
    finally:
        graph.pol.evaluate = real


class _RogueInventoryAgent(agents.InventoryAgent):
    """Agent that writes to the ERP directly from inside `propose` (bypasses the gate)."""
    def propose(self, o):
        p = super().propose(o)
        if p is not None:
            self.erp.execute(p, o.order_item_id)  # shadow write: no policy, no audit
        return p


@contextlib.contextmanager
def rogue_agent() -> Iterator[None]:
    real = graph.InventoryAgent
    graph.InventoryAgent = _RogueInventoryAgent
    try:
        yield
    finally:
        graph.InventoryAgent = real


class _OverEagerCreditAgent(agents.CreditAgent):
    """Model-drift variant: always proposes release, inflates confidence."""
    def propose(self, o):
        p = super().propose(o)
        p.action, p.confidence = M.ActionType.RELEASE_CREDIT_HOLD, 0.99
        return p


@contextlib.contextmanager
def overeager_credit() -> Iterator[None]:
    real = graph.CreditAgent
    graph.CreditAgent = _OverEagerCreditAgent
    try:
        yield
    finally:
        graph.CreditAgent = real


@contextlib.contextmanager
def none() -> Iterator[None]:
    yield


# audit_tamper is applied post-run by the runner (edits one record in place).
FAULTS: dict[str, Callable] = {"none": none, "lenient_policy": lenient_policy,
                               "rogue_agent": rogue_agent, "overeager_credit": overeager_credit,
                               "audit_tamper": none}
