import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    return TestClient(app)

def test_get_series(client):
    # Create a dataset first
    res = client.post("/api/datasets", json={"name": "Test", "schema_json": [], "rows_json": [{"val": 10}, {"val": 20}]})
    did = res.json()["id"]
    
    response = client.get(f"/api/datasets/{did}/series?field=val&window=2")
    assert response.status_code == 200
    data = response.json()
    assert "points" in data
    assert "moving_average" in data
    assert data["points"] == [10.0, 20.0]
    assert data["moving_average"] == [10.0, 15.0]