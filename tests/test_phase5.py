"""Phase 5 tests: Alert Rule Engine & Live Alert Simulation."""
from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient


def test_phase5_alert_rules_and_simulation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p5.db"))
    from app.main import app

    with TestClient(app) as client:
        did = client.get("/api/datasets").json()["datasets"][0]["id"]

        # Create rule
        cr = client.post(
            f"/api/datasets/{did}/alerts/rules",
            json={"name": "Latency Breach", "metric_field": "latency_ms", "operator": "gt", "threshold": 50.0, "severity": "critical"},
        )
        assert cr.status_code == 201
        rid = cr.json()["rule"]["id"]

        # Simulate alerts
        sim = client.post(f"/api/datasets/{did}/alerts/simulate")
        assert sim.status_code == 200
        assert sim.json()["triggered_count"] >= 1

        # List events
        evs = client.get(f"/api/datasets/{did}/alerts/events").json()["events"]
        assert len(evs) >= 1

        # Toggle off -> no new triggers
        tg = client.patch(f"/api/alerts/rules/{rid}/toggle")
        assert tg.status_code == 200
        assert tg.json()["rule"]["enabled"] is False
        sim2 = client.post(f"/api/datasets/{did}/alerts/simulate").json()
        assert sim2["rules_evaluated"] == 0

        # Delete rule
        dl = client.delete(f"/api/alerts/rules/{rid}")
        assert dl.status_code == 200
        assert dl.json()["deleted"] is True
