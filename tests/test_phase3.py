"""Phase 3 tests for MetricForge Console time-series & moving average endpoint."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase3_series_and_moving_average(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p3.db"))
    from app.main import app

    client = TestClient(app)
    did = client.get("/api/datasets").json()["datasets"][0]["id"]

    res = client.get(f"/api/datasets/{did}/series?field=latency_ms&window=3")
    assert res.status_code == 200
    body = res.json()
    assert body["field"] == "latency_ms"
    assert len(body["points"]) == 24
    assert len(body["moving_avg"]) == 24
    assert body["stats"]["max"] >= body["stats"]["p95"] >= body["stats"]["avg"] >= body["stats"]["min"]
