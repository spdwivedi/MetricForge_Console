# MetricForge Console — 10-Phase Architecture & Feature Specification

MetricForge Console is an interactive Live Analytics, Alert Rule Engine & Data Transformer Web App built with **FastAPI**, **SQLite WAL**, and a **Vanilla ES6 / SVG** single-page UI (zero external CDN calls, zero npm build step).

## Global Architecture & Visual Design Standards
- **Backend Entrypoint:** `app/main.py` exposing `app = FastAPI(title="MetricForge Console")` and serving `static/index.html` at `/` and static files at `/static/*`.
- **Database:** `app/db.py` using SQLite in `WAL` mode (`PRAGMA journal_mode=WAL;`) stored at `data/metricforge.db` (or `METRICFORGE_DB_PATH` env var).
- **UI Aesthetic:** Sleek dark observability console (`#090d16` background, `#111827` panels, `#1f2937` borders, `#10b981` emerald / `#f59e0b` amber / `#ef4444` crimson / `#38bdf8` sky accents), 3-zone layout (Top KPI & Filter Bar, Left Dataset & Transform Pipeline Builder, Main Interactive SVG Chart + Alert Simulator + Schema Validator), zero overlapping text, zero console errors, zero 4xx/5xx responses.
- **20+ Interactive Buttons Required** with exact DOM IDs documented below so automated real-user Playwright tests can click every control.

---

## Phase 1: Core FastAPI Skeleton, SQLite WAL Schema & Dataset Management
- **Backend (`app/db.py`, `app/main.py`, `app/models.py`):**
  - Initialize SQLite WAL tables: `datasets(id, name, schema_json, rows_json, created_at, updated_at)`, `alert_rules(id, dataset_id, name, metric_field, operator, threshold, severity, enabled, created_at)`, `alert_events(id, rule_id, dataset_id, severity, message, observed_value, created_at)`, `transform_presets(id, dataset_id, name, steps_json, created_at)`.
  - Seed 1 default dataset (`"API Latency & Throughput"`) with 24 timestamped metric rows (`ts`, `service`, `latency_ms`, `rps`, `error_rate`, `region`) on first boot if DB is empty.
  - Endpoints:
    - `GET /api/health` -> `{"status": "ok", "app": "MetricForge Console", "db_mode": "wal"}`
    - `GET /api/datasets` -> list datasets
    - `POST /api/datasets` -> create dataset
    - `GET /api/datasets/{did}` -> get dataset with rows & summary stats
    - `DELETE /api/datasets/{did}` -> delete dataset
- **Frontend (`static/index.html`, `static/styles.css`, `static/app.js`):**
  - Header with `"MetricForge Console"`, `#health-badge`, dataset selector `#dataset-select`, `#btn-new-dataset`, `#btn-seed-burst`, `#btn-refresh-data`.
  - New Dataset Modal (`#modal-new-dataset`) with `#input-dataset-name`, `#btn-create-dataset-confirm`, `#btn-close-modal`.
- **Tests (`tests/test_phase1.py`):** Verify `/api/health`, WAL mode, seed dataset, and CRUD lifecycle.

---

## Phase 2: Live Filter, Sort & Aggregation Pipeline Builder
- **Backend (`app/transformer.py`, wired into `app/main.py`):**
  - `POST /api/datasets/{did}/query` accepting `{"filter_field", "filter_op", "filter_value", "sort_by", "sort_dir", "limit", "group_by"}`.
  - Supports operators `gt`, `gte`, `lt`, `lte`, `eq`, `contains`, ascending/descending sort, and `group_by` aggregations (count, avg, min, max, p95).
- **Frontend:**
  - Interactive filter/sort bar: `#select-filter-field`, `#select-filter-op`, `#input-filter-value`, `#btn-apply-filter`, `#btn-clear-filter`, `#btn-sort-asc`, `#btn-sort-desc`, `#btn-group-service`.
  - Live data table `#data-table-body` and summary badge `#query-row-count`.
- **Tests (`tests/test_phase2.py`):** Verify filtering, sorting, and group-by aggregations.

---

## Phase 3: Interactive SVG Time-Series Chart with Zoom, Pan & Metric Switcher
- **Frontend (`static/chart.js` or module in `static/app.js`):**
  - Render crisp SVG line + area chart (`#metric-chart-svg`) with gridlines, Y-axis ticks, data point circles, and interactive hover tooltip `#chart-tooltip`.
  - Controls:
    - `#btn-metric-latency` (switch series to `latency_ms`)
    - `#btn-metric-rps` (switch series to `rps`)
    - `#btn-metric-errors` (switch series to `error_rate`)
    - `#btn-chart-zoom-in`, `#btn-chart-zoom-out`, `#btn-chart-reset`, `#btn-toggle-ma` (moving average overlay).
- **Backend:**
  - `GET /api/datasets/{did}/series?field=latency_ms&window=3` -> returns points + moving average series + min/max/avg/p95 stats.
- **Tests (`tests/test_phase3.py`):** Verify `/series` endpoint and moving-average calculations.

---

## Phase 4: Multi-Step Data Transformer Pipeline & Preset Persistence
- **Backend (`app/transformer.py`, wired into `app/main.py`):**
  - Chainable transformations: `clamp_outliers`, `normalize_0_1`, `scale_multiply`, `deduplicate`, `compute_sla_flag`.
  - Endpoints:
    - `POST /api/datasets/{did}/transform` -> previews or commits transformed rows.
    - `GET /api/datasets/{did}/presets` & `POST /api/datasets/{did}/presets` -> save/list transform presets.
- **Frontend:**
  - Transformer tab (`#tab-transform`) with `#btn-add-step-clamp`, `#btn-add-step-normalize`, `#btn-add-step-sla`, `#btn-run-transform`, `#btn-save-preset`, `#btn-reset-steps`.
- **Tests (`tests/test_phase4.py`):** Verify chained transforms and preset persistence.

---

## Phase 5: Alert Rule Engine & Live Alert Simulation
- **Backend (`app/alerts.py`, wired into `app/main.py`):**
  - Endpoints:
    - `GET /api/datasets/{did}/alerts/rules`
    - `POST /api/datasets/{did}/alerts/rules` (`name`, `metric_field`, `operator`, `threshold`, `severity`)
    - `PATCH /api/alerts/rules/{rid}/toggle`
    - `DELETE /api/alerts/rules/{rid}`
    - `POST /api/datasets/{did}/alerts/simulate` -> evaluates all enabled rules across dataset rows, writes triggered rows to `alert_events`, returns alert summary.
    - `GET /api/datasets/{did}/alerts/events` -> list alert events.
- **Frontend:**
  - Alerts tab (`#tab-alerts`) with `#input-alert-name`, `#select-alert-field`, `#input-alert-threshold`, `#select-alert-severity`, `#btn-add-alert-rule`, `#btn-simulate-alerts`, `#btn-ack-alerts`, and `#alert-events-list`.
- **Tests (`tests/test_phase5.py`):** Verify rule CRUD, threshold evaluation, and simulated alert event generation.

---

## Phase 6: Strict JSON Schema Validator & Anomaly Detector
- **Backend (`app/validator.py`, wired into `app/main.py`):**
  - Endpoints:
    - `POST /api/datasets/{did}/validate-schema` -> validates all rows against declared field types (`number`, `string`, `range`), returns `{"valid": bool, "checked_rows": int, "violations": [...]}`.
    - `POST /api/datasets/{did}/detect-anomalies` -> Z-score anomaly detector (`|z| > threshold`, default `2.0`), returns anomalous row indices & values.
- **Frontend:**
  - Validator tab (`#tab-validator`) with `#btn-run-schema-check`, `#btn-detect-anomalies`, `#validator-report-box`, and `#input-z-threshold`.
- **Tests (`tests/test_phase6.py`):** Verify schema violation detection and Z-score anomaly detection.

---

## Phase 7: Synthetic Telemetry Ingestion & Spike Stress Generator
- **Backend (`app/main.py`):**
  - `POST /api/datasets/{did}/ingest` -> append 1 or N rows (or generate realistic synthetic traffic burst / latency spike when `mode="spike"` or `mode="normal"`).
- **Frontend:**
  - Quick action buttons `#btn-ingest-normal`, `#btn-ingest-spike` that append live metrics, refresh the SVG chart, and re-run KPI calculations.
- **Tests (`tests/test_phase7.py`):** Verify normal and spike ingestion update row count and chart series.

---

## Phase 8: Portable CSV / JSON Import & Export Center
- **Backend (`app/io_export.py`, wired into `app/main.py`):**
  - `GET /api/datasets/{did}/export?format=json|csv` -> returns portable JSON bundle or CSV text.
  - `POST /api/datasets/import` -> imports JSON bundle (`name`, `rows`, optional `alert_rules`) into a new dataset.
- **Frontend:**
  - Import/Export tab (`#tab-io`) with `#btn-export-json`, `#btn-export-csv`, `#textarea-io-payload`, `#btn-import-payload`.
- **Tests (`tests/test_phase8.py`):** Verify JSON & CSV export and JSON import round-trip.

---

## Phase 9: Compare Snapshots, Quick Search & Density Controls
- **Backend (`app/main.py`):**
  - `GET /api/datasets/{did}/compare` -> compares first half vs second half of dataset (`delta_latency_pct`, `delta_rps_pct`, `delta_error_pct`, `trend`).
- **Frontend:**
  - `#btn-compare-halves`, `#compare-result-box`, `#input-row-search`, `#btn-toggle-density`.
- **Tests (`tests/test_phase9.py`):** Verify `/compare` delta percentages and trend calculation.

---

## Phase 10: Global System Summary, KPI Strip & Full Regression Hardening
- **Backend & Frontend:**
  - `GET /api/system/summary` -> aggregate counts of datasets, total rows, alert rules, triggered alerts, and presets.
  - Top KPI strip (`#kpi-datasets`, `#kpi-rows`, `#kpi-alerts`, `#kpi-p95`) + toast banner `#toast-banner`.
  - Complete regression suite (`tests/test_e2e_api.py`) validating all 10 phases cleanly.
