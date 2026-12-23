"""Import shim: load the system under test (SUT).

Default: the pinned, checksum-verified copy in ./vendor/oea (v0.1 multi-agent; see ADR-0001).
Set OEA_SOURCE=installed to evaluate an `oea` already importable from the environment
instead (including v0.2 governed workflow, which replaces `oea.agents` with `oea.handlers`).
"""
from __future__ import annotations
import hashlib
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
VENDOR = ROOT / "vendor"
PINNED_REPO = "https://github.com/padmanpisupati/order-exception-agents"
PINNED_COMMIT = "68e5e44ac6f88da61fb30813a4c14807df603f83"

if os.environ.get("OEA_SOURCE", "vendored") == "vendored" and str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

import oea  # noqa: E402
from oea import audit, erp, graph, hitl, llm, models, policy  # noqa: E402,F401

try:  # v0.1 supervisor/specialist agents
    from oea import agents  # noqa: E402,F401
except ImportError:
    agents = None  # type: ignore[assignment]

try:  # v0.2 deterministic governed workflow handlers
    from oea import handlers  # noqa: E402,F401
except ImportError:
    handlers = None  # type: ignore[assignment]


def sut_source() -> str:
    return "vendored" if Path(oea.__file__).resolve().is_relative_to(VENDOR) else "installed"


def sut_architecture() -> str:
    return "v0.2-governed-workflow" if handlers is not None and agents is None else "v0.1-multi-agent"


def verify_vendor() -> list[str]:
    """Return files whose sha256 differs from vendor/MANIFEST.sha256 (empty = intact)."""
    bad = []
    for line in (VENDOR / "MANIFEST.sha256").read_text().splitlines():
        digest, rel = line.split()
        p = VENDOR / rel
        if not p.exists():
            bad.append(rel)
            continue
        raw = p.read_bytes()
        if hashlib.sha256(raw).hexdigest() != digest and hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest() != digest:
            bad.append(rel)
    return bad
