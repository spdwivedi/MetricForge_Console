"""Phase 9 tests: Compare snapshots delta percentages and trend calculation."""
from fastapi.testclient import TestClient

from app.main import app


def test_phase9_compare_halves_trend(tmp_path, monkeypatch):
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p9.db"))
    rows = [
        {"ts": "2026-01-01T00:00:00Z", "service": "api", "latency_ms": 50.0, "rps": 400.0, "error_rate": 0.5, "region": "us-east"},
        {"ts": "2026-01-01T00:01:00Z", "service": "api", "latency_ms": 50.0, "rps": 400.0, "error_rate": 0.5, "region": "us-east"},
        {"ts": "2026-01-01T00:02:00Z", "service": "api", "latency_ms": 150.0, "rps": 500.0, "error_rate": 2.0, "region": "us-east"},
        {"ts": "2026-01-01T00:03:00Z", "service": "api", "latency_ms": 150.0, "rps": 500.0, "error_rate": 2.0, "region": "us-east"},
    ]
    with TestClient(app) as client:
        ds = client.post("/api/datasets", json={"name": "Compare Test", "rows": rows}).json()["dataset"]
        res = client.get(f"/api/datasets/{ds['id']}/compare")
        assert res.status_code == 200
        body = res.json()
        assert body["delta_latency_pct"] == 200.0
        assert body["delta_rps_pct"] == 25.0
        assert body["delta_error_pct"] == 300.0
        assert body["trend"] == "degrading"
