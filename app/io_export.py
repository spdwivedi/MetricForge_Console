import csv
import io
import json
from typing import Any, Dict, List, Optional
from fastapi import APIRouter, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from app.db import DEFAULT_SCHEMA, get_conn, row_to_dataset, utc_now

router = APIRouter()


class ImportPayload(BaseModel):
    name: str = Field(..., min_length=1)
    rows: List[Dict[str, Any]] = Field(default_factory=list)
    alert_rules: Optional[List[Dict[str, Any]]] = None
    schema_def: Optional[Dict[str, Any]] = None


@router.get("/api/datasets/{did}/export")
def export_dataset(did: int, format: str = Query("json", regex="^(json|csv)$")):
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        dataset = row_to_dataset(row)
        rows = dataset.get("rows", [])
        schema_def = dataset.get("schema_def", DEFAULT_SCHEMA)

        rule_rows = conn.execute(
            "SELECT * FROM alert_rules WHERE dataset_id = ?",
            (did,),
        ).fetchall()

        alert_rules = []
        for r in rule_rows:
            r_dict = dict(r)
            r_dict.pop("id", None)
            r_dict.pop("dataset_id", None)
            r_dict.pop("created_at", None)
            alert_rules.append(r_dict)
    finally:
        conn.close()

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        headers = set()
        for r in rows:
            if isinstance(r, dict):
                headers.update(r.keys())
        headers_list = sorted(list(headers)) if headers else ["id", "val"]
        writer.writerow(headers_list)
        for r in rows:
            if isinstance(r, dict):
                writer.writerow([r.get(h, "") for h in headers_list])
        csv_content = output.getvalue()
        return PlainTextResponse(
            content=csv_content,
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{dataset["name"]}_export.csv"'},
        )

    # JSON export
    bundle = {
        "name": dataset["name"],
        "schema_def": schema_def,
        "rows": rows,
        "alert_rules": alert_rules,
    }
    return JSONResponse(content=bundle)


@router.post("/api/datasets/import", status_code=status.HTTP_201_CREATED)
def import_dataset(payload: ImportPayload):
    now = utc_now()
    rows = payload.rows
    schema_def = payload.schema_def if payload.schema_def is not None else DEFAULT_SCHEMA
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO datasets (name, schema_json, rows_json, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
            (payload.name.strip(), json.dumps(schema_def), json.dumps(rows), now, now),
        )
        dataset_id = cur.lastrowid

        imported_rules_count = 0
        if payload.alert_rules:
            for rule in payload.alert_rules:
                rule_name = rule.get("name", "Imported Rule")
                field = rule.get("field", rule.get("metric_key", "latency_ms"))
                op = rule.get("op", rule.get("condition_type", "gt"))
                threshold = float(rule.get("threshold", 0.0))
                severity = rule.get("severity", "warning")
                conn.execute(
                    "INSERT INTO alert_rules (dataset_id, name, field, op, threshold, severity, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (dataset_id, rule_name, field, op, threshold, severity, now),
                )
                imported_rules_count += 1
        conn.commit()

        row = conn.execute("SELECT * FROM datasets WHERE id = ?", (dataset_id,)).fetchone()
        dataset = row_to_dataset(row)
    finally:
        conn.close()

    return {"dataset": dataset, "imported_rules": imported_rules_count}
