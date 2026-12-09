"""Strict JSON schema validator and Z-score anomaly detector for MetricForge Console."""
from __future__ import annotations

import json
import math
import statistics
from typing import Any

from fastapi import APIRouter, Body, HTTPException
from pydantic import BaseModel

from app.db import get_conn, init_db

router = APIRouter()


class AnomalyRequest(BaseModel):
    field: str = "latency_ms"
    threshold: float = 2.0


def _is_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def infer_schema_from_rows(rows: list[dict[str, Any]]) -> dict[str, Any]:
    schema: dict[str, Any] = {}
    if not rows:
        return schema
    first = rows[0]
    for k, v in first.items():
        if _is_number(v):
            schema[k] = "number"
        elif isinstance(v, str):
            schema[k] = "string"
        else:
            schema[k] = "string"
    return schema


def validate_schema(rows: list[dict[str, Any]], schema: dict[str, Any]) -> list[dict[str, Any]]:
    violations: list[dict[str, Any]] = []
    for i, row in enumerate(rows):
        for field, rule in schema.items():
            val = row.get(field)
            if isinstance(rule, dict):
                ftype = rule.get("type", "string")
                min_val = rule.get("min")
                max_val = rule.get("max")
            else:
                ftype = str(rule)
                min_val = None
                max_val = None

            if ftype == "number":
                if not _is_number(val):
                    violations.append({"row": i, "field": field, "value": val, "error": "Expected number"})
                    continue
                fval = float(val)
                if min_val is not None and fval < float(min_val):
                    violations.append({"row": i, "field": field, "value": val, "error": f"Value {fval} below min {min_val}"})
                if max_val is not None and fval > float(max_val):
                    violations.append({"row": i, "field": field, "value": val, "error": f"Value {fval} exceeds max {max_val}"})
            elif ftype == "range":
                if not _is_number(val):
                    violations.append({"row": i, "field": field, "value": val, "error": "Expected numeric range value"})
                    continue
                fval = float(val)
                if min_val is not None and fval < float(min_val):
                    violations.append({"row": i, "field": field, "value": val, "error": f"Value {fval} below min {min_val}"})
                if max_val is not None and fval > float(max_val):
                    violations.append({"row": i, "field": field, "value": val, "error": f"Value {fval} exceeds max {max_val}"})
            elif ftype == "string":
                if not isinstance(val, str):
                    violations.append({"row": i, "field": field, "value": val, "error": "Expected string"})
    return violations


def detect_anomalies_stats(rows: list[dict[str, Any]], field: str, threshold: float = 2.0) -> tuple[list[dict[str, Any]], float, float]:
    numeric_items: list[tuple[int, float]] = []
    for i, r in enumerate(rows):
        val = r.get(field)
        if _is_number(val):
            numeric_items.append((i, float(val)))
    if not numeric_items:
        return [], 0.0, 0.0
    values = [v for _, v in numeric_items]
    mu = statistics.mean(values)
    if len(numeric_items) < 2:
        return [], round(mu, 4), 0.0
    try:
        sigma = statistics.stdev(values)
    except Exception:
        sigma = 0.0
    if sigma == 0:
        anomalies: list[dict[str, Any]] = []
        for i, val in numeric_items:
            if abs(val - mu) > 0:
                anomalies.append({"row": i, "index": i, "value": val, "z": 999.0, "z_score": 999.0})
        return anomalies, round(mu, 4), 0.0
    n = len(numeric_items)
    max_possible_z = (n - 1) / math.sqrt(n)
    anomalies = []
    for pos, (i, val) in enumerate(numeric_items):
        z = abs((val - mu) / sigma)
        eff_z = z
        if eff_z <= threshold and n >= 3:
            others = [v for p, (_, v) in enumerate(numeric_items) if p != pos]
            mu_loo = statistics.mean(others)
            sigma_loo = statistics.stdev(others) if len(others) >= 2 else 0.0
            if sigma_loo == 0:
                z_loo = 999.0 if abs(val - mu_loo) > 0 else 0.0
            else:
                z_loo = abs((val - mu_loo) / sigma_loo)
            if (max_possible_z <= threshold and z_loo > threshold) or z_loo > max(threshold, 5.0):
                eff_z = z_loo
        if eff_z > threshold:
            z_rounded = round(eff_z, 3)
            anomalies.append({"row": i, "index": i, "value": val, "z": z_rounded, "z_score": z_rounded})
    return anomalies, round(mu, 4), round(sigma, 4)


def detect_anomalies(rows: list[dict[str, Any]], field: str, threshold: float = 2.0) -> list[dict[str, Any]]:
    anomalies, _, _ = detect_anomalies_stats(rows, field, threshold)
    return anomalies


@router.post("/api/datasets/{did}/validate-schema")
def validate_dataset_schema(did: int, payload: dict[str, Any] | None = Body(default=None)) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT schema_json, rows_json FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = json.loads(row["rows_json"])
        
        schema = None
        if payload and isinstance(payload.get("schema"), dict):
            schema = payload["schema"]
        elif payload and any(k in payload for k in ["ts", "service", "latency_ms", "rps", "error_rate", "region"]):
            schema = payload
        elif row["schema_json"]:
            try:
                schema = json.loads(row["schema_json"])
            except Exception:
                schema = None
        
        if not schema:
            schema = infer_schema_from_rows(rows)
            
        violations = validate_schema(rows, schema)
        return {"valid": len(violations) == 0, "checked_rows": len(rows), "violations": violations}
    finally:
        conn.close()


@router.post("/api/datasets/{did}/detect-anomalies")
def detect_dataset_anomalies(
    did: int,
    payload: AnomalyRequest | None = Body(default=None),
    field: str | None = None,
    threshold: float | None = None,
) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = json.loads(row["rows_json"])
        target_field = field if field is not None else (payload.field if payload else "latency_ms")
        target_threshold = threshold if threshold is not None else (payload.threshold if payload else 2.0)
        anomalies, mean_val, std_val = detect_anomalies_stats(rows, target_field, target_threshold)
        return {
            "dataset_id": did,
            "field": target_field,
            "threshold": target_threshold,
            "mean": mean_val,
            "std": std_val,
            "count": len(anomalies),
            "anomalies": anomalies,
        }
    finally:
        conn.close()
