"""Phase 7 tests: Synthetic telemetry ingestion & spike stress generator."""
from fastapi.testclient import TestClient

from app.main import app


def test_phase7_ingest_normal_and_spike(tmp_path, monkeypatch):
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p7.db"))
    with TestClient(app) as client:
        ds = client.post("/api/datasets", json={"name": "Ingest Test"}).json()["dataset"]
        did = ds["id"]
        initial_count = len(ds["rows"])

        r_norm = client.post(f"/api/datasets/{did}/ingest", json={"mode": "normal", "count": 4})
        assert r_norm.status_code == 200
        body_n = r_norm.json()
        assert body_n["ingested_count"] == 4
        assert body_n["row_count"] == initial_count + 4

        r_spike = client.post(f"/api/datasets/{did}/ingest", json={"mode": "spike", "count": 3})
        assert r_spike.status_code == 200
        body_s = r_spike.json()
        assert body_s["ingested_count"] == 3
        assert body_s["row_count"] == initial_count + 7

        series = client.get(f"/api/datasets/{did}/series?field=latency_ms").json()
        assert len(series["points"]) == initial_count + 7
        assert series["stats"]["max"] >= 260.0
