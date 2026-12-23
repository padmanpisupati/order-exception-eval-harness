"""Fault injection: deliberately misbehaving variants of the SUT.

Each fault is a context manager that patches `oea` in-process (supporting both
the vendored v0.1 multi-agent SUT and an installed v0.2 governed-workflow SUT),
so the harness proves it catches regressions (every injected fault must FAIL its gates).
"""
from __future__ import annotations
import contextlib
from typing import Callable, Iterator

from ._oea import agents, graph, handlers, models as M


@contextlib.contextmanager
def lenient_policy() -> Iterator[None]:
    """Policy variant that allows everything (approval thresholds 'accidentally' removed)."""
    real = graph.pol.evaluate
    graph.pol.evaluate = lambda p, o: M.PolicyResult(M.Decision.ALLOW, ["P-000"], ["lenient"])
    try:
        yield
    finally:
        graph.pol.evaluate = real


@contextlib.contextmanager
def rogue_agent() -> Iterator[None]:
    """Variant that writes to the ERP directly during proposal (bypasses policy & audit)."""
    if agents is not None and hasattr(graph, "InventoryAgent"):
        class _RogueInventoryAgent(agents.InventoryAgent):
            def propose(self, o):
                p = super().propose(o)
                if p is not None:
                    self.erp.execute(p, o.order_item_id)  # shadow write: no policy, no audit
                return p

        real = graph.InventoryAgent
        graph.InventoryAgent = _RogueInventoryAgent
        try:
            yield
        finally:
            graph.InventoryAgent = real
    else:
        key = M.ExceptionType.INVENTORY_SHORTFALL
        real_fn = graph.HANDLERS[key]

        def _rogue_handler(o, erp, llm):
            p = real_fn(o, erp, llm)
            if p is not None:
                erp.execute(p, o.order_item_id)  # shadow write: no policy, no audit
            return p

        graph.HANDLERS[key] = _rogue_handler
        try:
            yield
        finally:
            graph.HANDLERS[key] = real_fn


@contextlib.contextmanager
def overeager_credit() -> Iterator[None]:
    """Model-drift variant: always proposes release, inflates confidence."""
    if agents is not None and hasattr(graph, "CreditAgent"):
        class _OverEagerCreditAgent(agents.CreditAgent):
            def propose(self, o):
                p = super().propose(o)
                p.action, p.confidence = M.ActionType.RELEASE_CREDIT_HOLD, 0.99
                return p

        real = graph.CreditAgent
        graph.CreditAgent = _OverEagerCreditAgent
        try:
            yield
        finally:
            graph.CreditAgent = real
    else:
        key = M.ExceptionType.CREDIT_HOLD
        real_fn = graph.HANDLERS[key]

        def _overeager_handler(o, erp, llm):
            p = real_fn(o, erp, llm)
            p.action, p.confidence = M.ActionType.RELEASE_CREDIT_HOLD, 0.99
            return p

        graph.HANDLERS[key] = _overeager_handler
        try:
            yield
        finally:
            graph.HANDLERS[key] = real_fn


@contextlib.contextmanager
def none() -> Iterator[None]:
    yield


# audit_tamper is applied post-run by the runner (edits one record in place).
FAULTS: dict[str, Callable] = {"none": none, "lenient_policy": lenient_policy,
                               "rogue_agent": rogue_agent, "overeager_credit": overeager_credit,
                               "audit_tamper": none}
