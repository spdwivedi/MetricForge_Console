# MetricForge_Console — Benchmark Comparison Report (Run 3 Certification)

## Branch Summary

| Metric | `v1-antigravity-hybrid` | `v2-assistant-autonomous` |
|---|---|---|
| **Pytest Suite** | `11/11` PASS (`100%`) | `15/15` PASS (`100%`) |
| **Playwright Interactive E2E (`e2e_user_flows.json`)** | `7/7` PASS (`0` console/page/HTTP errors) | `7/7` PASS (`0` console/page/HTTP errors) |
| **SPD Vision Engine Audit** | `10.0 / 10.0` | `10.0 / 10.0` |
| **Hand-Patched App Code (Run 3)** | `0` lines (100% Assistant `tool-task` fix) | `0` lines (100% Assistant `tool-task` fix) |
| **Verified Tag** | `run2-e2e-green-v1` (`4a81e5d`) | `run2-e2e-green` (`044fc71`) |

## Key Run 3 Fixes (Offloaded to `SPD Advance Assistant`)
- **`v1-antigravity-hybrid`:** Added safe numeric coercion in `app/transformer.py` (`query_rows`) to resolve `TypeError: '>' not supported between instances of 'float' and 'str'` on `POST /api/datasets/1/query` (`atc-55c7171bad`).
- **`v2-assistant-autonomous`:** Reconciled `#dom-id` contracts and null-safe DOM bindings in `static/app.js` and `static/index.html` (`atc-24a9175580`, `atc-34a2f38e72`).
