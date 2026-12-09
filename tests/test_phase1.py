import pytest
import os
import json
from fastapi.testclient import TestClient

# Ensure test DB is clean or configured
from app.main import app
from app.db import init_db, DB_PATH

client = TestClient(app)

def setup_module(module):
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

def test_health_check():
    response = client.get("/api/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["app"] == "MetricForge Console"
    assert data["db_mode"] == "wal"

def test_seeded_dataset():
    response = client.get("/api/datasets")
    assert response.status_code == 200
    datasets = response.json()
    assert len(datasets) >= 1
    default_ds = datasets[0]
    assert default_ds["name"] == "API Latency & Throughput"
    assert len(default_ds["rows_json"]) == 24

def test_dataset_crud():
    # Create Dataset
    new_ds = {"name": "Test Dataset", "schema_json": [{"name": "val", "type": "number"}], "rows_json": [{"val": 10}]}
    create_res = client.post("/api/datasets", json=new_ds)
    assert create_res.status_code == 201
    created = create_res.json()
    did = created["id"]
    assert created["name"] == "Test Dataset"

    # Get Dataset
    get_res = client.get(f"/api/datasets/{did}")
    assert get_res.status_code == 200
    fetched = get_res.json()
    assert fetched["id"] == did
    assert fetched["summary_stats"]["total_rows"] == 1

    # Delete Dataset
    del_res = client.delete(f"/api/datasets/{did}")
    assert del_res.status_code == 200
    assert del_res.json()["status"] == "deleted"

    # Confirm Deletion
    get_again = client.get(f"/api/datasets/{did}")
    assert get_again.status_code == 404

if __name__ == "__main__":
    pytest.main()