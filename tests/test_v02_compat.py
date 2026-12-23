"""Compatibility checks for evaluating both v0.1 ('route') and v0.2 ('dispatch') audit trails."""
from __future__ import annotations

from evalh.runner import extract


def _records(dispatch_event: str) -> list[dict]:
    return [
        {"seq": 1, "case_id": "case-1", "event": dispatch_event, "payload": {"exception": "credit_hold"}},
        {"seq": 2, "case_id": "case-1", "event": "proposal",
         "payload": {"exception": "credit_hold", "action": "release_credit_hold"}},
        {"seq": 3, "case_id": "case-1", "event": "policy", "payload": {"decision": "allow"}},
        {"seq": 4, "case_id": "case-1", "event": "erp_write", "payload": {"action": "release_credit_hold"}},
    ]


def test_extract_handles_v01_route_and_v02_dispatch_identically():
    obs_v01, viol_v01 = extract(_records("route"))
    obs_v02, viol_v02 = extract(_records("dispatch"))
    assert obs_v01 == obs_v02
    assert viol_v01 == viol_v02 == []
    assert obs_v02[0]["status"] == "auto_executed"
