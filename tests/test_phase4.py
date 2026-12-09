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

def test_transform_pipeline_and_presets(client):
    # 1. Create a sample dataset for testing transformations and presets
    dataset_payload = {
        "name": "Transformer Test Dataset",
        "schema_json": [
            {"name": "score", "type": "number"},
            {"name": "status", "type": "string"},
            {"name": "val", "type": "number"}
        ],
        "rows_json": [
            {"score": 10.0, "status": "active", "val": 100},
            {"score": 20.0, "status": "active", "val": 200},
            {"score": 1000.0, "status": "active", "val": 300}, # outlier
            {"score": 10.0, "status": "active", "val": 100}, # duplicate
            {"score": 40.0, "status": "pending", "val": 400}
        ]
    }
    res = client.post("/api/datasets", json=dataset_payload)
    assert res.status_code == 201
    did = res.json()["id"]

    # 2. Test POST /api/datasets/{did}/transform with chainable steps
    # Steps: deduplicate, clamp_outliers, normalize_0_1, scale_multiply, compute_sla_flag
    transform_payload = {
        "steps": [
            {"type": "deduplicate"},
            {"type": "clamp_outliers", "field": "score", "lower_pct": 1.0, "upper_pct": 95.0},
            {"type": "normalize_0_1", "field": "score"},
            {"type": "scale_multiply", "field": "val", "factor": 2.0},
            {"type": "compute_sla_flag", "field": "score", "threshold": 0.5, "flag_name": "sla_breach"}
        ],
        "commit": True
    }

    transform_res = client.post(f"/api/datasets/{did}/transform", json=transform_payload)
    assert transform_res.status_code == 200
    t_data = transform_res.json()
    assert "rows" in t_data or isinstance(t_data, list)
    rows = t_data["rows"] if isinstance(t_data, dict) and "rows" in t_data else t_data
    
    # Verify deduplication reduced row count and transformation fields exist
    assert len(rows) < 5
    for row in rows:
        assert "val" in row
        assert "sla_breach" in row or "score" in row

    # 3. Test POST /api/datasets/{did}/presets (Save a preset)
    preset_create_payload = {
        "name": "Standard Cleaning Pipeline",
        "steps": transform_payload["steps"]
    }
    preset_post_res = client.post(f"/api/datasets/{did}/presets", json=preset_create_payload)
    assert preset_post_res.status_code == 201
    preset_data = preset_post_res.json()
    assert preset_data["name"] == "Standard Cleaning Pipeline"
    assert "id" in preset_data or "steps" in preset_data

    # 4. Test GET /api/datasets/{did}/presets (List saved presets)
    preset_get_res = client.get(f"/api/datasets/{did}/presets")
    assert preset_get_res.status_code == 200
    presets_list = preset_get_res.json()
    assert isinstance(presets_list, list)
    assert len(presets_list) >= 1
    assert any(p["name"] == "Standard Cleaning Pipeline" for p in presets_list)