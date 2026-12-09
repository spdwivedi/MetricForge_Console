import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db, DB_PATH

@pytest.fixture(autouse=True)
def setup_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

@pytest.fixture
def client():
    return TestClient(app)

def test_phase8_export_and_import_roundtrip(client):
    # 1. Create a dataset with rows and alert rules
    dataset_payload = {
        "name": "Portable Test Dataset",
        "schema_json": [
            {"name": "latency_ms", "type": "number"},
            {"name": "error_count", "type": "number"},
            {"name": "payload_size_bytes", "type": "number"}
        ],
        "rows_json": [
            {"timestamp": "2023-10-25T10:00:00Z", "latency_ms": 45.0, "error_count": 0, "payload_size_bytes": 1024},
            {"timestamp": "2023-10-25T11:00:00Z", "latency_ms": 120.5, "error_count": 2, "payload_size_bytes": 2048}
        ]
    }
    res = client.post("/api/datasets", json=dataset_payload)
    assert res.status_code == 201
    did = res.json()["id"]

    # 2. Test GET /api/datasets/{did}/export?format=json
    export_json_res = client.get(f"/api/datasets/{did}/export?format=json")
    assert export_json_res.status_code == 200
    export_data = export_json_res.json()
    assert "dataset" in export_data or "name" in export_data

    # 3. Test GET /api/datasets/{did}/export?format=csv
    export_csv_res = client.get(f"/api/datasets/{did}/export?format=csv")
    assert export_csv_res.status_code == 200
    assert "text/csv" in export_csv_res.headers.get("content-type", "")
    assert "latency_ms" in export_csv_res.text

    # 4. Test POST /api/datasets/import (JSON import round-trip)
    import_payload = {
        "name": "Imported Dataset Roundtrip",
        "rows": [
            {"timestamp": "2023-10-25T12:00:00Z", "latency_ms": 35.0, "error_count": 0, "payload_size_bytes": 512}
        ],
        "alert_rules": [
            {"metric_name": "latency_ms", "operator": ">", "threshold": 100.0, "alert_email": "test@example.com", "is_active": True}
        ]
    }
    import_res = client.post("/api/datasets/import", json=import_payload)
    assert import_res.status_code == 201
    imported_ds = import_res.json()
    assert imported_ds["name"] == "Imported Dataset Roundtrip"
    assert "id" in imported_ds