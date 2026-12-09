"""Phase 8 tests for MetricForge Console export and import round-trip."""
from __future__ import annotations

from pathlib import Path
from fastapi.testclient import TestClient


def test_phase8_export_and_import_roundtrip(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("METRICFORGE_DB_PATH", str(tmp_path / "mf_p8.db"))
    from app.main import app

    client = TestClient(app)

    # Fetch initial seed dataset
    ds = client.get("/api/datasets").json()["datasets"][0]
    did = ds["id"]

    # 1. Test GET /api/datasets/{did}/export?format=json
    res_json = client.get(f"/api/datasets/{did}/export?format=json")
    assert res_json.status_code == 200
    export_data = res_json.json()
    assert "name" in export_data
    assert "rows" in export_data
    assert isinstance(export_data["rows"], list)

    # 2. Test GET /api/datasets/{did}/export?format=csv
    res_csv = client.get(f"/api/datasets/{did}/export?format=csv")
    assert res_csv.status_code == 200
    assert "text/csv" in res_csv.headers.get("content-type", "")
    assert len(res_csv.text) > 0

    # 3. Test POST /api/datasets/import round-trip
    import_payload = {
        "name": f"Imported {export_data['name']}",
        "rows": export_data["rows"],
        "alert_rules": export_data.get("alert_rules", []),
    }
    res_import = client.post("/api/datasets/import", json=import_payload)
    assert res_import.status_code == 201
    imported_ds = res_import.json()["dataset"]
    assert imported_ds["name"] == f"Imported {export_data['name']}"
    assert imported_ds["row_count"] == len(export_data["rows"])

    # 4. Verify the imported dataset can be fetched
    new_did = imported_ds["id"]
    get_res = client.get(f"/api/datasets/{new_did}")
    assert get_res.status_code == 200
    assert get_res.json()["dataset"]["name"] == f"Imported {export_data['name']}"