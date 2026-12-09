import sys
import os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db, DB_PATH

@pytest.fixture(autouse=True)
def setup_module_db():
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

@pytest.fixture
def client():
    return TestClient(app)

def test_phase7_ingest_modes(client):
    # 1. Create a base dataset for ingestion testing
    dataset_payload = {
        "name": "Phase 7 Ingest Test Dataset",
        "schema_json": [
            {"name": "ts", "type": "string"},
            {"name": "cpu_usage", "type": "number"},
            {"name": "latency_ms", "type": "number"}
        ],
        "rows_json": [
            {"ts": "2023-10-25T00:00:00Z", "cpu_usage": 35.0, "latency_ms": 45.0}
        ]
    }
    create_res = client.post("/api/datasets", json=dataset_payload)
    assert create_res.status_code == 201
    did = create_res.json()["id"]

    # 2. Test POST /api/datasets/{did}/ingest with mode=normal
    ingest_normal_res = client.post(f"/api/datasets/{did}/ingest", json={"mode": "normal", "count": 5})
    assert ingest_normal_res.status_code in (200, 201)
    normal_data = ingest_normal_res.json()
    assert "total_rows" in normal_data or "rows_json" in normal_data

    # Verify dataset row count updated via GET
    get_res = client.get(f"/api/datasets/{did}")
    assert get_res.status_code == 200
    ds_details = get_res.json()
    assert ds_details["summary_stats"]["total_rows"] > 1

    # 3. Test POST /api/datasets/{did}/ingest with mode=spike
    ingest_spike_res = client.post(f"/api/datasets/{did}/ingest", json={"mode": "spike", "count": 3})
    assert ingest_spike_res.status_code in (200, 201)

    # 4. Verify series endpoint works and returns updated points & moving average
    series_res = client.get(f"/api/datasets/{did}/series?field=cpu_usage&window=2")
    assert series_res.status_code == 200
    series_data = series_res.json()
    assert "points" in series_data
    assert "moving_average" in series_data
    assert len(series_data["points"]) > 1