import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from app.db import get_db_connection

router = APIRouter()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _infer_schema(rows: List[Dict[str, Any]]) -> List[Dict[str, str]]:
    if not rows:
        return []
    col_types: Dict[str, str] = {}
    for row in rows:
        for k, v in row.items():
            if k not in col_types:
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    col_types[k] = "number"
                else:
                    col_types[k] = "string"
    return [{"name": k, "type": t} for k, t in col_types.items()]


class DatasetImportPayload(BaseModel):
    name: str
    rows: Optional[List[Dict[str, Any]]] = None
    rows_json: Optional[List[Dict[str, Any]]] = None
    schema_def: Optional[List[Dict[str, Any]]] = Field(default=None, alias="schema")
    schema_json: Optional[List[Dict[str, Any]]] = None
    alert_rules: Optional[List[Dict[str, Any]]] = None

    model_config = {"populate_by_name": True}


@router.get("/api/datasets/{did}/export")
def export_dataset(did: int, format: str = Query("json", pattern="^(json|csv)$")):
    conn = get_db_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM datasets WHERE id = ?", (did,))
    row = cur.fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Dataset not found")

    schema = json.loads(row["schema_json"])
    metric_rows = json.loads(row["rows_json"])

    cur.execute(
        "SELECT id, dataset_id, name, metric_field, operator, threshold, severity, enabled, created_at FROM alert_rules WHERE dataset_id = ? ORDER BY id ASC",
        (did,),
    )
    a_rows = cur.fetchall()
    alert_rules = [
        {
            "id": r["id"],
            "dataset_id": r["dataset_id"],
            "name": r["name"],
            "metric_field": r["metric_field"],
            "operator": r["operator"],
            "threshold": r["threshold"],
            "severity": r["severity"],
            "enabled": bool(r["enabled"]),
            "created_at": r["created_at"],
        }
        for r in a_rows
    ]
    conn.close()

    if format == "csv":
        output = io.StringIO()
        fieldnames: List[str] = [col["name"] for col in schema if "name" in col]
        for mr in metric_rows:
            for k in mr.keys():
                if k not in fieldnames:
                    fieldnames.append(k)
        if fieldnames:
            writer = csv.DictWriter(output, fieldnames=fieldnames, extrasaction="ignore")
            writer.writeheader()
            for mr in metric_rows:
                writer.writerow(mr)
        safe_name = row["name"].replace('"', "")
        return Response(
            content=output.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{safe_name}_export.csv"'},
        )

    dataset = {
        "id": row["id"],
        "name": row["name"],
        "schema_json": schema,
        "rows_json": metric_rows,
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
    }
    payload = {
        "dataset": dataset,
        "name": row["name"],
        "schema": schema,
        "rows": metric_rows,
        "alert_rules": alert_rules,
    }
    return Response(content=json.dumps(payload, indent=2), media_type="application/json")


@router.post("/api/datasets/import", status_code=status.HTTP_201_CREATED)
def import_dataset(payload: DatasetImportPayload):
    rows = payload.rows if payload.rows is not None else (payload.rows_json or [])
    schema = payload.schema_json or payload.schema_def or _infer_schema(rows)

    conn = get_db_connection()
    cur = conn.cursor()
    now_str = _utc_now()

    cur.execute(
        "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
        (payload.name, json.dumps(schema), json.dumps(rows), now_str, now_str),
    )
    new_did = cur.lastrowid

    if payload.alert_rules:
        for rule in payload.alert_rules:
            metric_field = rule.get("metric_field") or rule.get("metric_name") or "latency_ms"
            op = rule.get("operator", ">")
            thresh = float(rule.get("threshold", 0.0))
            rule_name = rule.get("name") or f"Imported {metric_field} {op} {thresh}"
            severity = rule.get("severity", "warning")
            enabled_val = rule.get("enabled", rule.get("is_active", True))
            enabled = 1 if enabled_val else 0
            created = rule.get("created_at") or now_str
            cur.execute(
                "INSERT INTO alert_rules (dataset_id, name, metric_field, operator, threshold, severity, enabled, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (new_did, rule_name, metric_field, op, thresh, severity, enabled, created),
            )

    conn.commit()
    cur.execute("SELECT * FROM datasets WHERE id = ?", (new_did,))
    ds_row = cur.fetchone()
    conn.close()

    return {
        "id": ds_row["id"],
        "name": ds_row["name"],
        "schema_json": json.loads(ds_row["schema_json"]),
        "rows_json": json.loads(ds_row["rows_json"]),
        "created_at": ds_row["created_at"],
        "updated_at": ds_row["updated_at"],
    }
