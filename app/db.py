"""SQLite WAL persistence layer for MetricForge Console."""
from __future__ import annotations

import json
import math
import os
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

DEFAULT_DB_PATH = Path(__file__).resolve().parent.parent / "data" / "metricforge.db"


def get_db_path() -> Path:
    env_path = os.environ.get("METRICFORGE_DB_PATH", "").strip()
    p = Path(env_path) if env_path else DEFAULT_DB_PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(str(get_db_path()), timeout=10.0)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    return conn


DEFAULT_SCHEMA = {
    "ts": {"type": "string"},
    "service": {"type": "string"},
    "latency_ms": {"type": "number", "min": 0, "max": 5000},
    "rps": {"type": "number", "min": 0, "max": 100000},
    "error_rate": {"type": "number", "min": 0, "max": 100},
    "region": {"type": "string"},
}


def build_seed_rows() -> list[dict[str, Any]]:
    services = ["auth-api", "billing-core", "search-edge", "ingest-gateway"]
    regions = ["us-east-1", "eu-west-1", "ap-south-1"]
    base = datetime(2026, 12, 8, 6, 0, tzinfo=timezone.utc)
    rows: list[dict[str, Any]] = []
    for i in range(24):
        ts = (base + timedelta(minutes=i * 5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        latency = round(42.0 + 18.0 * math.sin(i / 3.0) + (i % 5) * 7.5 + (65.0 if i == 17 else 0.0), 2)
        rps = round(320.0 + 45.0 * math.cos(i / 4.0) + (i % 4) * 22.0, 1)
        err = round(0.4 + (0.3 * (i % 3)) + (3.2 if i == 17 else 0.0), 2)
        rows.append(
            {
                "ts": ts,
                "service": services[i % len(services)],
                "latency_ms": latency,
                "rps": rps,
                "error_rate": err,
                "region": regions[i % len(regions)],
            }
        )
    return rows


def init_db() -> str:
    conn = get_conn()
    try:
        mode = conn.execute("PRAGMA journal_mode=WAL;").fetchone()[0]
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS datasets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                schema_json TEXT NOT NULL,
                rows_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS alert_rules (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                metric_field TEXT NOT NULL,
                operator TEXT NOT NULL DEFAULT 'gt',
                threshold REAL NOT NULL,
                severity TEXT NOT NULL DEFAULT 'warning',
                enabled INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS alert_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                rule_id INTEGER NOT NULL,
                dataset_id INTEGER NOT NULL,
                severity TEXT NOT NULL,
                message TEXT NOT NULL,
                observed_value REAL NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );
            CREATE TABLE IF NOT EXISTS transform_presets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                dataset_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                steps_json TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
            );
            """
        )
        cnt = conn.execute("SELECT COUNT(*) FROM datasets").fetchone()[0]
        if cnt == 0:
            now = utc_now()
            conn.execute(
                "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                ("API Latency & Throughput", json.dumps(DEFAULT_SCHEMA), json.dumps(build_seed_rows()), now, now),
            )
        conn.commit()
        return str(mode).lower()
    finally:
        conn.close()


def row_to_dataset(row: sqlite3.Row) -> dict[str, Any]:
    rows = json.loads(row["rows_json"])
    def safe_float(val):
        try: return float(val)
        except (ValueError, TypeError): return 0.0
    latencies = sorted(safe_float(r.get("latency_ms", 0)) for r in rows) if rows else [0.0]
    p95_idx = min(len(latencies) - 1, int(0.95 * (len(latencies) - 1)))
    return {
        "id": row["id"],
        "name": row["name"],
        "schema": json.loads(row["schema_json"]),
        "rows": rows,
        "row_count": len(rows),
        "p95_latency": round(latencies[p95_idx], 2),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
