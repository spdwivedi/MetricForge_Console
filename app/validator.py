from fastapi import APIRouter, HTTPException, Query
from typing import List, Dict, Any, Optional
import json
import math
from app.db import get_db_connection

router = APIRouter(prefix="/api/datasets", tags=["validator"])

def _is_number(val: Any) -> bool:
    if isinstance(val, bool): return False
    if isinstance(val, (int, float)): return not (math.isnan(val) or math.isinf(val))
    return False

@router.post("/{did}/validate-schema")
def validate_schema(did: str):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT schema_json, rows_json FROM datasets WHERE id = ?", (did,))
    ds = cursor.fetchone()
    conn.close()
    if not ds: raise HTTPException(status_code=404, detail="Dataset not found")
    schema = json.loads(ds["schema_json"]) if ds["schema_json"] else {}
    rows = json.loads(ds["rows_json"]) if ds["rows_json"] else []
    violations = []
    for i, row in enumerate(rows):
        for field, fdef in schema.items():
            val = row.get(field)
            if fdef.get("required") and (val is None or val == ""): violations.append({"row_index": i, "field": field, "issue": "Missing required field"})
            elif val is not None:
                if fdef.get("type") == "number" and not _is_number(val): violations.append({"row_index": i, "field": field, "issue": "Expected number"})
                elif fdef.get("type") == "string" and not isinstance(val, str): violations.append({"row_index": i, "field": field, "issue": "Expected string"})
                if _is_number(val):
                    if "min" in fdef and val < fdef["min"]: violations.append({"row_index": i, "field": field, "issue": "Below min"})
                    if "max" in fdef and val > fdef["max"]: violations.append({"row_index": i, "field": field, "issue": "Exceeds max"})
    return {"valid": len(violations) == 0, "checked_rows": len(rows), "violations": violations}

@router.post("/{did}/detect-anomalies")
def detect_anomalies(did: str, threshold: float = Query(2.0)):
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,))
    ds = cursor.fetchone()
    conn.close()
    if not ds: raise HTTPException(status_code=404, detail="Dataset not found")
    rows = json.loads(ds["rows_json"]) if ds["rows_json"] else []
    anomalies = []
    for field in ["score", "latency"]:
        vals = [r[field] for r in rows if field in r and _is_number(r[field])]
        if not vals: continue
        mean = sum(vals) / len(vals)
        std = (sum((x - mean)**2 for x in vals) / len(vals))**0.5
        if std == 0: continue
        for i, r in enumerate(rows):
            if field in r and _is_number(r[field]) and abs((r[field] - mean) / std) > threshold:
                anomalies.append({"row_index": i, "field": field, "value": r[field]})
    return {"threshold": threshold, "total_anomalies": len(anomalies), "anomalies": anomalies}