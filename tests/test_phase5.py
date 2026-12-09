import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)

def test_phase5_alerts_crud_and_simulation():
    # 1. Create a dataset first so we have a valid did
    ds_res = client.post("/api/datasets", json={"name": "Alerts Test Dataset", "csv_data": "metric_a,value\na,10\nb,20\nc,150"})
    assert ds_res.status_code in (200, 201)
    ds_data = ds_res.json()
    did = ds_data.get("id") or ds_data.get("dataset_id") or 1

    # 2. Get alert rules (should be empty initially)
    res = client.get(f"/api/datasets/{did}/alerts/rules")
    assert res.status_code == 200

    # 3. Create alert rule
    rule_payload = {
        "name": "High Value Alert",
        "metric_field": "value",
        "operator": ">",
        "threshold": 50,
        "severity": "high"
    }
    create_res = client.post(f"/api/datasets/{did}/alerts/rules", json=rule_payload)
    assert create_res.status_code in (200, 201)
    rule_data = create_res.json()
    rid = rule_data.get("id") or rule_data.get("rule_id")

    # 4. Toggle rule
    if rid:
        toggle_res = client.patch(f"/api/alerts/rules/{rid}/toggle")
        assert toggle_res.status_code == 200

    # 5. Simulate alerts
    sim_res = client.post(f"/api/datasets/{did}/alerts/simulate")
    assert sim_res.status_code == 200

    # 6. Get alert events
    events_res = client.get(f"/api/datasets/{did}/alerts/events")
    assert events_res.status_code == 200

    # 7. Delete rule
    if rid:
        del_res = client.delete(f"/api/alerts/rules/{rid}")
        assert del_res.status_code in (200, 204)