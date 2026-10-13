"""Golden-set I/O. One JSON object per line; see docs/data.md for the schema."""
from __future__ import annotations
import hashlib
import json
from pathlib import Path


def load(path: Path) -> list[dict]:
    return [json.loads(l) for l in path.read_text().splitlines() if l.strip()]


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()
