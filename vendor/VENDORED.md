# Vendored system under test: `oea`

| Field | Value |
|---|---|
| Upstream | https://github.com/padmanpisupati/order-exception-agents |
| Path | `src/oea/` |
| Pinned commit | `68e5e44ac6f88da61fb30813a4c14807df603f83` |
| Modifications | **None.** Byte-identical copy; checksums in `MANIFEST.sha256` are verified by `tests/test_harness.py` and recorded in every eval report. |
| License | MIT (same author) |

To evaluate a different revision, either replace this folder and regenerate
`MANIFEST.sha256` in the same PR (the baseline diff then shows the impact), or set
`OEA_SOURCE=installed` and put another `oea` on `PYTHONPATH`. See ADR-0001.
