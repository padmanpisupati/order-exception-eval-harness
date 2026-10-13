# ADR-0001: Vendor a pinned, checksummed copy of the system under test

**Status:** Accepted

## Context
The harness must be self-contained and reproducible: a reviewer should clone it and get the
same scorecard without network access or credentials. Package 1 (`oea`) is public, but it is
a reference repo without packaging metadata (no `pyproject.toml`), so `pip install git+…` is
not available without modifying it, and a floating dependency would make baselines drift.

## Decision
Copy `src/oea` byte-for-byte into `vendor/oea` at commit `68e5e44`, record sha256 checksums in
`vendor/MANIFEST.sha256`, verify them in tests, and stamp source + commit into every report.
`OEA_SOURCE=installed` lets CI evaluate any other `oea` on the path (e.g. a PR branch of the
workflow repo) against the same frozen golden set and baseline.

## Consequences
+ Offline, deterministic, one-clone reproducibility; baseline always tied to a known SUT.
+ Upgrading the SUT is an explicit PR whose baseline diff is the impact assessment.
− Two copies of the code exist; mitigated by the checksum manifest and the pin in VENDORED.md.
− If the workflow repo later adds packaging, switch to a pinned `git+…@<sha>` requirement with
  the vendored copy as fallback.
