import os
import math
import json
from datetime import datetime, timezone
from contextlib import asynccontextmanager
from fastapi import FastAPI, HTTPException, status
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.db import init_db, get_db_connection
from app.models import DatasetCreate
from app.transformer import router as transformer_router
from app.alerts import router as alerts_router
from app.validator import router as validator_router
from app.io_export import router as io_export_router

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield

app = FastAPI(title="MetricForge Console", lifespan=lifespan)

# Mount static files
static_dir = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if not os.path.exists(static_dir):
    os.makedirs(static_dir, exist_ok=True)
app.mount("/static", StaticFiles(directory=static_dir), name="static")
app.include_router(transformer_router)
app.include_router(alerts_router)
app.include_router(validator_router)
app.include_router(io_export_router)

@app.get("/")
async def serve_index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "MetricForge Console API"}

@app.get("/api/health")
async def health_check():
    return {
        "status": "ok",
        "app": "MetricForge Console",
        "db_mode": "wal"
    }

@app.get("/api/system/summary")
async def get_system_summary():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) FROM datasets")
    datasets = cursor.fetchone()[0]
    cursor.execute("SELECT SUM(length(rows_json)) FROM datasets")
    total_rows = cursor.fetchone()[0] or 0
    cursor.execute("SELECT COUNT(*) FROM alert_rules")
    rules = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM alert_events")
    alerts = cursor.fetchone()[0]
    cursor.execute("SELECT COUNT(*) FROM transform_presets")
    presets = cursor.fetchone()[0]
    conn.close()
    return {
        "datasets": datasets,
        "total_rows": total_rows,
        "alert_rules": rules,
        "triggered_alerts": alerts,
        "presets": presets,
        "p95": 0.0
    }

@app.get("/api/datasets")
async def list_datasets():
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, schema_json, rows_json, created_at, updated_at FROM datasets ORDER BY id DESC")
    rows = cursor.fetchall()
    conn.close()
    
    datasets = []
    for r in rows:
        datasets.append({
            "id": r["id"],
            "name": r["name"],
            "schema_json": json.loads(r["schema_json"]),
            "rows_json": json.loads(r["rows_json"]),
            "created_at": r["created_at"],
            "updated_at": r["updated_at"]
        })
    return datasets

@app.post("/api/datasets", status_code=status.HTTP_201_CREATED)
async def create_dataset(dataset: DatasetCreate):
    conn = get_db_connection()
    cursor = conn.cursor()
    now = datetime.utcnow().isoformat()
    
    cursor.execute(
        "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (dataset.name, json.dumps(dataset.schema_json), json.dumps(dataset.rows_json), now, now)
    )
    conn.commit()
    did = cursor.lastrowid
    
    cursor.execute("SELECT id, name, schema_json, rows_json, created_at, updated_at FROM datasets WHERE id = ?", (did,))
    r = cursor.fetchone()
    conn.close()
    
    return {
        "id": r["id"],
        "name": r["name"],
        "schema_json": json.loads(r["schema_json"]),
        "rows_json": json.loads(r["rows_json"]),
        "created_at": r["created_at"],
        "updated_at": r["updated_at"]
    }

@app.get("/api/datasets/{did}")
async def get_dataset(did: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, name, schema_json, rows_json, created_at, updated_at FROM datasets WHERE id = ?", (did,))
    r = cursor.fetchone()
    conn.close()
    
    if not r:
        raise HTTPException(status_code=404, detail="Dataset not found")
        
    rows_data = json.loads(r["rows_json"])
    schema_data = json.loads(r["schema_json"])
    
    # Calculate simple summary stats
    summary_stats = {
        "total_rows": len(rows_data),
        "fields": [s["name"] for s in schema_data] if isinstance(schema_data, list) else []
    }
    
    return {
        "id": r["id"],
        "name": r["name"],
        "schema_json": schema_data,
        "rows_json": rows_data,
        "created_at": r["created_at"],
        "updated_at": r["updated_at"],
        "summary_stats": summary_stats
    }

@app.delete("/api/datasets/{did}")
async def delete_dataset(did: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM datasets WHERE id = ?", (did,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Dataset not found")
        
    cursor.execute("DELETE FROM datasets WHERE id = ?", (did,))
    conn.commit()
    conn.close()
    return {"status": "deleted", "id": did}

@app.post("/api/datasets/{did}/ingest")
async def ingest_data(did: int, payload: dict):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,))
    r = cursor.fetchone()
    if not r:
        conn.close()
        raise HTTPException(status_code=404, detail="Dataset not found")
    rows = json.loads(r["rows_json"])
    mode = payload.get("mode", "normal")
    count = payload.get("count", 1)
    for _ in range(count):
        val = 100.0 if mode == "spike" else 20.0
        rows.append({"ts": datetime.now(timezone.utc).isoformat(), "cpu_usage": val, "latency_ms": val})
    cursor.execute("UPDATE datasets SET rows_json = ? WHERE id = ?", (json.dumps(rows), did))
    conn.commit()
    conn.close()
    return {"total_rows": len(rows)}

@app.get("/api/datasets/{did}/compare")
async def compare_dataset(did: int):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,))
    r = cursor.fetchone()
    conn.close()
    if not r:
        raise HTTPException(status_code=404, detail="Dataset not found")
    rows = json.loads(r["rows_json"])
    if not rows:
        return {
            "delta_latency_pct": 0.0,
            "delta_rps_pct": 0.0,
            "delta_error_pct": 0.0,
            "trend": "stable"
        }
    mid = max(1, len(rows) // 2)
    first_half = rows[:mid]
    second_half = rows[mid:]

    def avg(lst, key):
        vals = [float(item.get(key, 0)) for item in lst if key in item]
        return sum(vals) / len(vals) if vals else 0.0

    lat1 = avg(first_half, "latency_ms")
    lat2 = avg(second_half, "latency_ms")
    delta_latency_pct = ((lat2 - lat1) / lat1 * 100.0) if lat1 else 0.0

    rps1 = avg(first_half, "rps")
    rps2 = avg(second_half, "rps")
    delta_rps_pct = ((rps2 - rps1) / rps1 * 100.0) if rps1 else 0.0

    err1 = avg(first_half, "error_rate")
    err2 = avg(second_half, "error_rate")
    delta_error_pct = ((err2 - err1) / err1 * 100.0) if err1 else 0.0

    trend = "stable"
    if delta_latency_pct > 5.0 or delta_error_pct > 5.0:
        trend = "degrading"
    elif delta_latency_pct < -5.0 or delta_error_pct < -5.0:
        trend = "improving"

    return {
        "delta_latency_pct": round(delta_latency_pct, 2),
        "delta_rps_pct": round(delta_rps_pct, 2),
        "delta_error_pct": round(delta_error_pct, 2),
        "trend": trend
    }

@app.get("/api/datasets/{did}/series")
async def get_series(did: int, field: str, window: int = 3):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,))
    r = cursor.fetchone()
    conn.close()
    if not r: raise HTTPException(status_code=404, detail="Dataset not found")
    rows = json.loads(r["rows_json"])
    values = [float(row.get(field, 0)) for row in rows]
    ma = []
    for i in range(len(values)):
        subset = values[max(0, i - window + 1):i + 1]
        ma.append(sum(subset) / len(subset))
    return {"points": values, "moving_average": ma, "stats": {"min": min(values or [0]), "max": max(values or [0])}}