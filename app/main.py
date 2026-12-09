"""FastAPI application entrypoint for MetricForge Console."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.alerts import router as alerts_router
from app.db import DEFAULT_SCHEMA, build_seed_rows, get_conn, init_db, row_to_dataset, utc_now
from app.transformer import query_rows, transformer_router
from app.models import DatasetCreate
from app.validator import router as validator_router
from app.io_export import router as io_export_router

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="MetricForge Console", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(transformer_router)
app.include_router(alerts_router)
app.include_router(validator_router)
app.include_router(io_export_router)


@app.on_event("startup")
def _startup() -> None:
    init_db()


@app.get("/")
def serve_index() -> FileResponse:
    return FileResponse(str(STATIC_DIR / "index.html"))


@app.get("/api/health")
def health() -> dict[str, Any]:
    mode = init_db()
    return {"status": "ok", "app": "MetricForge Console", "db_mode": mode}


@app.get("/api/datasets")
def list_datasets() -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        rows = conn.execute("SELECT * FROM datasets ORDER BY id ASC").fetchall()
        return {"datasets": [row_to_dataset(r) for r in rows]}
    finally:
        conn.close()


@app.post("/api/datasets", status_code=201)
def create_dataset(payload: DatasetCreate) -> dict[str, Any]:
    init_db()
    now = utc_now()
    rows = payload.rows if payload.rows is not None else build_seed_rows()[:8]
    schema_def = payload.schema_def if payload.schema_def is not None else DEFAULT_SCHEMA
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), json.dumps(schema_def), json.dumps(rows), now, now),
        )
        did = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        return {"dataset": row_to_dataset(row)}
    finally:
        conn.close()


@app.get("/api/datasets/{did}")
def get_dataset(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        return {"dataset": row_to_dataset(row)}
    finally:
        conn.close()


@app.delete("/api/datasets/{did}")
def delete_dataset(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM datasets WHERE id = ?", (did,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Dataset not found")
        return {"deleted": True, "id": did}
    finally:
        conn.close()


@app.post("/api/datasets/{did}/query")
def query_dataset(did: int, payload: dict[str, Any]) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        ds = row_to_dataset(row)
        return query_rows(
            ds["rows"],
            filter_field=payload.get("filter_field"),
            filter_op=payload.get("filter_op"),
            filter_value=payload.get("filter_value"),
            sort_by=payload.get("sort_by"),
            sort_dir=payload.get("sort_dir", "asc"),
            limit=payload.get("limit"),
            group_by=payload.get("group_by"),
        )
    finally:
        conn.close()


@app.get("/api/datasets/{did}/series")
def dataset_series(did: int, field: str = "latency_ms", window: int = 3) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = json.loads(row["rows_json"])
        win = max(1, min(int(window), 20))
        vals: list[float] = []
        points: list[dict[str, Any]] = []
        for r in rows:
            val = float(r.get(field, 0.0) or 0.0)
            vals.append(val)
            points.append({"ts": r.get("ts", ""), "service": r.get("service", ""), "value": round(val, 3)})
        ma: list[float] = []
        for i in range(len(vals)):
            seg = vals[max(0, i - win + 1) : i + 1]
            ma.append(round(sum(seg) / len(seg), 3))
        svals = sorted(vals) if vals else [0.0]
        p95 = svals[min(len(svals) - 1, int(0.95 * (len(svals) - 1)))]
        return {
            "dataset_id": did,
            "field": field,
            "window": win,
            "points": points,
            "moving_avg": ma,
            "stats": {
                "min": round(min(svals), 3),
                "max": round(max(svals), 3),
                "avg": round(sum(svals) / len(svals), 3),
                "p95": round(p95, 3),
            },
        }
    finally:
        conn.close()


@app.post("/api/datasets/{did}/ingest")
def ingest_telemetry(did: int, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Phase 7: Append explicit rows or generate synthetic normal/spike telemetry rows."""
    init_db()
    body = payload or {}
    mode = str(body.get("mode", "normal")).strip().lower()
    count = max(1, min(int(body.get("count", 5 if mode == "spike" else 3) or 1), 100))
    explicit_rows = body.get("rows")

    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        existing = json.loads(row["rows_json"])
        base_idx = len(existing)
        services = ["api-gateway", "auth-svc", "worker-pool", "ledger-db"]
        regions = ["us-east", "eu-west", "ap-south"]
        now_ts = utc_now()

        if isinstance(explicit_rows, list) and explicit_rows:
            added = list(explicit_rows)
        else:
            added = []
            for i in range(count):
                idx = base_idx + i
                if mode == "spike":
                    lat = round(260.0 + (idx % 5) * 42.5, 2)
                    rps = round(920.0 + (idx % 4) * 65.0, 2)
                    err = round(4.2 + (idx % 3) * 1.6, 2)
                else:
                    lat = round(38.0 + (idx % 6) * 7.5, 2)
                    rps = round(420.0 + (idx % 5) * 30.0, 2)
                    err = round(0.25 + (idx % 4) * 0.15, 2)
                added.append({
                    "ts": now_ts,
                    "service": services[idx % len(services)],
                    "latency_ms": lat,
                    "rps": rps,
                    "error_rate": err,
                    "region": regions[idx % len(regions)],
                })

        updated_rows = existing + added
        conn.execute(
            "UPDATE datasets SET rows_json = ?, updated_at = ? WHERE id = ?",
            (json.dumps(updated_rows), now_ts, did),
        )
        conn.commit()
        fresh = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        ds = row_to_dataset(fresh)
        return {
            "dataset_id": did,
            "mode": mode,
            "ingested_count": len(added),
            "row_count": len(updated_rows),
            "dataset": ds,
        }
    finally:
        conn.close()


@app.get("/api/system/summary")
def get_system_summary() -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        ds_count = conn.execute("SELECT count(*) FROM datasets").fetchone()[0]
        total_rows = 0
        for row in conn.execute("SELECT rows_json FROM datasets").fetchall():
            total_rows += len(json.loads(row[0]))
        alert_rules = conn.execute("SELECT count(*) FROM alert_rules").fetchone()[0]
        triggered = conn.execute("SELECT count(*) FROM alert_events").fetchone()[0]
        presets = conn.execute("SELECT count(*) FROM transform_presets").fetchone()[0]
        return {"datasets": ds_count, "total_rows": total_rows, "alert_rules": alert_rules, "triggered_alerts": triggered, "presets": presets}
    finally:
        conn.close()

@app.get("/api/datasets/{did}/compare")
def compare_dataset_halves(did: int) -> dict[str, Any]:
    """Phase 9: Compare first half vs second half of dataset rows."""
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = json.loads(row["rows_json"])
        if len(rows) < 2:
            return {
                "dataset_id": did,
                "first_half_count": len(rows),
                "second_half_count": 0,
                "delta_latency_pct": 0.0,
                "delta_rps_pct": 0.0,
                "delta_error_pct": 0.0,
                "trend": "stable",
            }
        mid = len(rows) // 2
        first, second = rows[:mid], rows[mid:]

        def _avg(items: list[dict[str, Any]], key: str) -> float:
            vals = [float(r.get(key, 0.0) or 0.0) for r in items]
            return sum(vals) / len(vals) if vals else 0.0

        def _delta_pct(a: float, b: float) -> float:
            if abs(a) < 1e-9:
                return 0.0 if abs(b) < 1e-9 else 100.0
            return round(((b - a) / abs(a)) * 100.0, 2)

        d_lat = _delta_pct(_avg(first, "latency_ms"), _avg(second, "latency_ms"))
        d_rps = _delta_pct(_avg(first, "rps"), _avg(second, "rps"))
        d_err = _delta_pct(_avg(first, "error_rate"), _avg(second, "error_rate"))
        if d_lat > 10.0 or d_err > 15.0:
            trend = "degrading"
        elif d_lat < -10.0 and d_err <= 5.0:
            trend = "improving"
        else:
            trend = "stable"
        return {
            "dataset_id": did,
            "first_half_count": len(first),
            "second_half_count": len(second),
            "delta_latency_pct": d_lat,
            "delta_rps_pct": d_rps,
            "delta_error_pct": d_err,
            "trend": trend,
        }
    finally:
        conn.close()

