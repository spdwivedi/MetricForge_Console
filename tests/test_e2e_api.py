import pytest
import pytest_asyncio
from httpx import AsyncClient, ASGITransport
import app.main as main_mod

@pytest.fixture(autouse=True)
def setup_test_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_metricforge.db"
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(db_file))
    main_mod.DB_PATH = str(db_file)
    yield

@pytest_asyncio.fixture
async def client():
    async with AsyncClient(transport=ASGITransport(app=main_mod.app), base_url="http://test") as ac:
        yield ac

@pytest.mark.asyncio
async def test_full_e2e_workflow(client):
    res = await client.get("/api/health")
    assert res.status_code == 200

    ds_payload = {"name": "E2E Test", "schema_def": {"ts": "datetime", "latency_ms": "float"}}
    res = await client.post("/api/datasets", json=ds_payload)
    assert res.status_code in [200, 201]
    dataset_id = res.json()["dataset"]["id"]

    res = await client.post(f"/api/datasets/{dataset_id}/ingest", json={"count": 3})
    assert res.status_code == 200

    res = await client.post(f"/api/datasets/{dataset_id}/query", json={"limit": 10})
    assert res.status_code == 200

    res = await client.get(f"/api/datasets/{dataset_id}/series")
    assert res.status_code == 200

    res = await client.post(f"/api/datasets/{dataset_id}/transform", json={"steps": [{"op": "compute_sla_flag"}]})
    assert res.status_code == 200

    res = await client.post(f"/api/datasets/{dataset_id}/presets", json={"name": "test"})
    assert res.status_code == 200

    res = await client.get(f"/api/system/summary")
    assert res.status_code == 200
    assert "datasets" in res.json()