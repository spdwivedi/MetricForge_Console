"""Phase 1 tests for MetricForge Console."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase1_health_wal_and_dataset_crud(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p1.db"))
    from app.main import app

    with TestClient(app) as client:
        h = client.get("/api/health")
        assert h.status_code == 200
        assert h.json()["status"] == "ok"
        assert h.json()["db_mode"] == "wal"

        listed = client.get("/api/datasets")
        assert listed.status_code == 200
        assert len(listed.json()["datasets"]) == 1
        assert listed.json()["datasets"][0]["row_count"] == 24

        created = client.post("/api/datasets", json={"name": "Checkout SLOs"})
        assert created.status_code == 201
        did = created.json()["dataset"]["id"]

        got = client.get(f"/api/datasets/{did}")
        assert got.status_code == 200
        assert got.json()["dataset"]["name"] == "Checkout SLOs"

        deleted = client.delete(f"/api/datasets/{did}")
        assert deleted.status_code == 200
        assert deleted.json()["deleted"] is True