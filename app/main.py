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

STATIC_DIR = Path(__file__).resolve().parent.parent / "static"

app = FastAPI(title="MetricForge Console", version="1.0.0")
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
app.include_router(transformer_router)
app.include_router(alerts_router)
app.include_router(validator_router)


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