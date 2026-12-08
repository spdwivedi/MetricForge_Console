import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_transform_pipeline():
    # Create dataset
    resp = client.post("/api/datasets", json={"name": "test", "rows": [{"val": 10}, {"val": 1000}]})
    did = resp.json()["dataset"]["id"]
    # Transform
    resp = client.post(f"/api/datasets/{did}/transform", json={"steps": [{"op": "clamp_outliers", "field": "val"}]})
    assert resp.status_code == 200
    assert len(resp.json()["rows"]) == 2

def test_presets():
    resp = client.post("/api/datasets/1/presets", json={"name": "p1"})
    assert resp.status_code == 200
    resp = client.get("/api/datasets/1/presets")
    assert resp.status_code == 200
    assert "presets" in resp.json()