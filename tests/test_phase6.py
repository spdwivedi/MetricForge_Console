import pytest
import os
import sys
from fastapi.testclient import TestClient

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
from app.main import app
from app.db import init_db, DB_PATH

client = TestClient(app)

@pytest.fixture(autouse=True)
def setup_module_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

def test_phase6_schema_validation_and_anomalies():
    # 1. Create a dataset with schema definitions and rows containing valid/invalid types & anomalies
    dataset_payload = {
        "name": "Phase 6 Test Dataset",
        "schema_json": {
            "score": {"type": "number", "min": 0, "max": 100},
            "status": {"type": "string", "required": True},
            "latency": {"type": "range", "min": 10, "max": 500}
        },
        "rows_json": [
            {"score": 45.0, "status": "active", "latency": 120.0},
            {"score": 999.0, "status": "active", "latency": 150.0}, # anomaly / above max
            {"score": "not_a_number", "status": "pending", "latency": 50.0}, # schema violation
            {"score": 50.0, "status": "", "latency": 80.0}, # missing/empty required
            {"score": 52.0, "status": "active", "latency": 45.0}
        ]
    }
    
    create_res = client.post("/api/datasets", json=dataset_payload)
    assert create_res.status_code == 201
    did = create_res.json()["id"]

    # 2. Test POST /api/datasets/{did}/validate-schema
    val_res = client.post(f"/api/datasets/{did}/validate-schema")
    assert val_res.status_code == 200
    val_data = val_res.json()
    assert "valid" in val_data
    assert "checked_rows" in val_data
    assert "violations" in val_data
    assert isinstance(val_data["violations"], list)
    assert len(val_data["violations"]) > 0

    # 3. Test POST /api/datasets/{did}/detect-anomalies
    anom_res = client.post(f"/api/datasets/{did}/detect-anomalies?threshold=1.5")
    assert anom_res.status_code == 200
    anom_data = anom_res.json()
    assert "threshold" in anom_data
    assert "total_anomalies" in anom_data
    assert "anomalies" in anom_data
    assert isinstance(anom_data["anomalies"], list)
    # The score 999.0 should be detected as a statistical anomaly with threshold 1.5
    assert any(a["field"] == "score" and float(a["value"]) == 999.0 for a in anom_data["anomalies"])