"""Phase 6 tests for MetricForge Console strict JSON schema validator and Z-score anomaly detector."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase6_schema_validation_and_anomalies(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p6.db"))
    from app.main import app

    client = TestClient(app)

    # 1. Create a dataset with valid schema and clean rows
    clean_rows = [
        {"ts": "2026-12-08T06:00:00SZ", "service": "auth-api", "latency_ms": 42.5, "rps": 320.0, "error_rate": 0.4, "region": "us-east-1"},
        {"ts": "2026-12-08T06:05:00SZ", "service": "billing-core", "latency_ms": 55.0, "rps": 310.0, "error_rate": 0.5, "region": "eu-west-1"}
    ]
    created = client.post("/api/datasets", json={"name": "Validator Valid Dataset", "rows": clean_rows})
    assert created.status_code == 201
    did = created.json()["dataset"]["id"]

    # Verify schema validation returns valid=True
    val_res = client.post(f"/api/datasets/{did}/validate-schema")
    assert val_res.status_code == 200
    val_body = val_res.json()
    assert val_body["valid"] is True
    assert val_body["checked_rows"] == 2
    assert len(val_body["violations"]) == 0

    # 2. Create a dataset with schema violations
    violation_rows = [
        {"ts": "2026-12-08T06:00:00SZ", "service": "auth-api", "latency_ms": "not-a-number", "rps": 320.0, "error_rate": 0.4, "region": "us-east-1"},
        {"ts": "2026-12-08T06:05:00SZ", "service": "billing-core", "latency_ms": 55.0, "rps": 310.0, "error_rate": 150.0, "region": "eu-west-1"}
    ]
    created_bad = client.post("/api/datasets", json={"name": "Validator Violation Dataset", "rows": violation_rows})
    assert created_bad.status_code == 201
    bad_did = created_bad.json()["dataset"]["id"]

    bad_val_res = client.post(f"/api/datasets/{bad_did}/validate-schema")
    assert bad_val_res.status_code == 200
    bad_body = bad_val_res.json()
    assert bad_body["valid"] is False
    assert bad_body["checked_rows"] == 2
    assert len(bad_body["violations"]) > 0

    # 3. Test Z-score anomaly detection with an injected latency outlier
    outlier_rows = [
        {"ts": "2026-12-08T06:00:00SZ", "service": "auth-api", "latency_ms": 40.0, "rps": 300.0, "error_rate": 0.1, "region": "us-east-1"},
        {"ts": "2026-12-08T06:05:00SZ", "service": "auth-api", "latency_ms": 42.0, "rps": 305.0, "error_rate": 0.2, "region": "us-east-1"},
        {"ts": "2026-12-08T06:10:00SZ", "service": "auth-api", "latency_ms": 41.0, "rps": 302.0, "error_rate": 0.1, "region": "us-east-1"},
        {"ts": "2026-12-08T06:15:00SZ", "service": "auth-api", "latency_ms": 43.0, "rps": 308.0, "error_rate": 0.2, "region": "us-east-1"},
        {"ts": "2026-12-08T06:20:00SZ", "service": "auth-api", "latency_ms": 1500.0, "rps": 310.0, "error_rate": 5.0, "region": "us-east-1"}
    ]
    created_outlier = client.post("/api/datasets", json={"name": "Anomaly Dataset", "rows": outlier_rows})
    assert created_outlier.status_code == 201
    out_did = created_outlier.json()["dataset"]["id"]

    anomaly_res = client.post(
        f"/api/datasets/{out_did}/detect-anomalies",
        json={"field": "latency_ms", "threshold": 2.0}
    )
    assert anomaly_res.status_code == 200
    anomaly_body = anomaly_res.json()
    assert anomaly_body["field"] == "latency_ms"
    assert anomaly_body["count"] >= 1
    anomalous_vals = [a["value"] for a in anomaly_body["anomalies"]]
    assert 1500.0 in anomalous_vals