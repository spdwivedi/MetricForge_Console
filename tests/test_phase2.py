"""Phase 2 tests for MetricForge Console live filter, sort & group-by query pipeline."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase2_query_filter_sort_and_group_by(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p2.db"))
    from app.main import app

    client = TestClient(app)
    ds = client.get("/api/datasets").json()["datasets"][0]
    did = ds["id"]

    res = client.post(
        f"/api/datasets/{did}/query",
        json={"filter_field": "latency_ms", "filter_op": "gt", "filter_value": 50, "sort_by": "latency_ms", "sort_dir": "desc"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["filtered_count"] > 0
    vals = [r["latency_ms"] for r in body["rows"]]
    assert all(v > 50 for v in vals)
    assert vals == sorted(vals, reverse=True)

    grp = client.post(f"/api/datasets/{did}/query", json={"group_by": "service"})
    assert grp.status_code == 200
    groups = grp.json()["groups"]
    assert "auth-api" in groups
    assert groups["auth-api"]["count"] >= 1
    assert groups["auth-api"]["p95_latency"] > 0
