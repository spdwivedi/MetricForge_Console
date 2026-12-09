import os
import json
import sqlite3
from datetime import datetime

DB_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "metricforge.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Enable WAL mode
    cursor.execute("PRAGMA journal_mode=WAL;")
    
    # Create tables
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS datasets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            schema_json TEXT NOT NULL,
            rows_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alert_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dataset_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            metric_field TEXT NOT NULL,
            operator TEXT NOT NULL,
            threshold REAL NOT NULL,
            severity TEXT NOT NULL,
            enabled INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS alert_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_id INTEGER NOT NULL,
            dataset_id INTEGER NOT NULL,
            severity TEXT NOT NULL,
            message TEXT NOT NULL,
            observed_value REAL NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (rule_id) REFERENCES alert_rules(id) ON DELETE CASCADE,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
    """)
    
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS transform_presets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            dataset_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            steps_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (dataset_id) REFERENCES datasets(id) ON DELETE CASCADE
        )
    """)
    
    # Seed default dataset if empty
    cursor.execute("SELECT COUNT(*) as count FROM datasets")
    count = cursor.fetchone()["count"]
    if count == 0:
        now = datetime.utcnow().isoformat()
        schema = [
            {"name": "ts", "type": "string"},
            {"name": "service", "type": "string"},
            {"name": "latency_ms", "type": "number"},
            {"name": "rps", "type": "number"},
            {"name": "error_rate", "type": "number"},
            {"name": "region", "type": "string"}
        ]
        
        rows = []
        services = ["auth-service", "payment-service", "order-api", "user-service"]
        regions = ["us-east-1", "us-west-2", "eu-central-1"]
        
        for i in range(24):
            hour = str(i).zfill(2)
            rows.append({
                "ts": f"2023-10-25T{hour}:00:00Z",
                "service": services[i % len(services)],
                "latency_ms": round(45.0 + (i * 3.5) % 80, 2),
                "rps": 120 + (i * 15) % 300,
                "error_rate": round(0.01 + (i * 0.005) % 0.05, 4),
                "region": regions[i % len(regions)]
            })
            
        cursor.execute(
            "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            ("API Latency & Throughput", json.dumps(schema), json.dumps(rows), now, now)
        )
        
    conn.commit()
    conn.close()