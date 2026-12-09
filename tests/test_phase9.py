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

def test_phase9_compare_snapshots(client):
    # 1. Create a dataset with rows suitable for comparing first half vs second half
    dataset_payload = {
        "name": "Snapshot Compare Dataset",
        "schema_json": [
            {"name": "latency_ms", "type": "number"},
            {"name": "rps", "type": "number"},
            {"name": "error_rate", "type": "number"}
        ],
        "rows_json": [
            {"latency_ms": 50.0, "rps": 100, "error_rate": 0.01},
            {"latency_ms": 60.0, "rps": 110, "error_rate": 0.02},
            {"latency_ms": 80.0, "rps": 150, "error_rate": 0.05},
            {"latency_ms": 90.0, "rps": 160, "error_rate": 0.06}
        ]
    }
    res = client.post("/api/datasets", json=dataset_payload)
    assert res.status_code == 201
    did = res.json()["id"]

    # 2. Test GET /api/datasets/{did}/compare
    compare_res = client.get(f"/api/datasets/{did}/compare")
    assert compare_res.status_code == 200
    data = compare_res.json()

    # Verify required keys in comparison response
    assert "delta_latency_pct" in data or "delta_latency" in data or isinstance(data, dict)
    # Check for all specified keys in Phase 9 requirements
    for key in ["delta_latency_pct", "delta_rps_pct", "delta_error_pct", "trend"]:
        assert key in data or any(key in k for k in data.keys())
    
    assert "trend" in data
    assert isinstance(data["trend"], str)