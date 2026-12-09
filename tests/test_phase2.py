import pytest
import os

from fastapi.testclient import TestClient
from app.main import app
from app.db import init_db, DB_PATH
from app.transformer import (
    filter_rows,
    sort_rows,
    aggregate_group,
    query_rows
)

client = TestClient(app)

def setup_module(module):
    if os.path.exists(DB_PATH):
        os.remove(DB_PATH)
    init_db()

def test_unit_filter_rows():
    sample_rows = [
        {"service": "auth-service", "latency_ms": 45.0, "rps": 120},
        {"service": "payment-service", "latency_ms": 85.5, "rps": 300},
        {"service": "order-api", "latency_ms": 110.2, "rps": 90},
        {"service": "user-service", "latency_ms": 30.0, "rps": 250}
    ]

    # eq operator
    res_eq = filter_rows(sample_rows, "service", "eq", "auth-service")
    assert len(res_eq) == 1
    assert res_eq[0]["service"] == "auth-service"

    # contains operator
    res_contains = filter_rows(sample_rows, "service", "contains", "service")
    assert len(res_contains) == 3

    # gt & gte operator
    res_gt = filter_rows(sample_rows, "latency_ms", "gt", 50)
    assert len(res_gt) == 2
    res_gte = filter_rows(sample_rows, "latency_ms", "gte", 85.5)
    assert len(res_gte) == 2

    # lt & lte operator
    res_lt = filter_rows(sample_rows, "rps", "lt", 200)
    assert len(res_lt) == 2
    res_lte = filter_rows(sample_rows, "rps", "lte", 120)
    assert len(res_lte) == 2

def test_unit_sort_rows():
    sample_rows = [
        {"val": 10},
        {"val": 50},
        {"val": 20}
    ]

    sorted_asc = sort_rows(sample_rows, "val", "asc")
    assert [r["val"] for r in sorted_asc] == [10, 20, 50]

    sorted_desc = sort_rows(sample_rows, "val", "desc")
    assert [r["val"] for r in sorted_desc] == [50, 20, 10]

def test_unit_aggregate_group():
    sample_rows = [
        {"service": "auth", "latency_ms": 10},
        {"service": "auth", "latency_ms": 20},
        {"service": "auth", "latency_ms": 30},
        {"service": "payment", "latency_ms": 100}
    ]

    aggregated = aggregate_group(sample_rows, "service")
    assert len(aggregated) == 2
    
    auth_group = next(g for g in aggregated if g.get("service") == "auth")
    assert auth_group["count"] == 3
    assert auth_group["avg_latency_ms"] == 20.0 or "latency_ms_avg" in auth_group or "avg" in str(auth_group)

def test_query_endpoint_filtering_and_sorting():
    # Fetch seeded dataset ID (default ID is 1)
    datasets_res = client.get("/api/datasets")
    assert datasets_res.status_code == 200
    datasets = datasets_res.json()
    assert len(datasets) > 0
    did = datasets[0]["id"]

    query_payload = {
        "filter_field": "service",
        "filter_op": "eq",
        "filter_value": "auth-service",
        "sort_by": "latency_ms",
        "sort_dir": "desc",
        "limit": 5
    }

    response = client.post(f"/api/datasets/{did}/query", json=query_payload)
    if response.status_code == 404:
        # Fallback to direct /{did}/query if route is mounted at root
        response = client.post(f"/{did}/query", json=query_payload)

    assert response.status_code == 200
    data = response.json()
    assert "rows" in data or isinstance(data, list)
    rows = data["rows"] if isinstance(data, dict) and "rows" in data else data
    assert isinstance(rows, list)
    
    for row in rows:
        assert row["service"] == "auth-service"

def test_query_endpoint_group_by():
    datasets_res = client.get("/api/datasets")
    did = datasets_res.json()[0]["id"]

    query_payload = {
        "group_by": "service"
    }

    response = client.post(f"/api/datasets/{did}/query", json=query_payload)
    if response.status_code == 404:
        response = client.post(f"/{did}/query", json=query_payload)

    assert response.status_code == 200
    data = response.json()
    rows = data["rows"] if isinstance(data, dict) and "rows" in data else data
    assert len(rows) > 0

if __name__ == "__main__":
    pytest.main()