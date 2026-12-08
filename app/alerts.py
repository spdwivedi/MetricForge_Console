"""Phase 5: Alert Rule Engine & Live Alert Simulation for MetricForge Console."""
from __future__ import annotations

import json
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db import get_conn, init_db, utc_now

router = APIRouter(tags=["alerts"])

_VALID_OPS = {"gt", "gte", "lt", "lte", "eq", ">", ">=", "<", "<=", "=="}
_VALID_SEVERITIES = {"info", "warning", "critical"}


class AlertRuleCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    metric_field: str = Field(..., min_length=1, max_length=64)
    operator: str = Field(default="gt")
    threshold: float
    severity: str = Field(default="warning")


def _compare(val: float, op: str, threshold: float) -> bool:
    if op in ("gt", ">"):
        return val > threshold
    if op in ("gte", ">="):
        return val >= threshold
    if op in ("lt", "<"):
        return val < threshold
    if op in ("lte", "<="):
        return val <= threshold
    if op in ("eq", "=="):
        return val == threshold
    return False


def _row_to_rule(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "dataset_id": row["dataset_id"],
        "name": row["name"],
        "metric_field": row["metric_field"],
        "operator": row["operator"],
        "threshold": float(row["threshold"]),
        "severity": row["severity"],
        "enabled": bool(row["enabled"]),
        "created_at": row["created_at"],
    }


def _row_to_event(row: Any) -> dict[str, Any]:
    return {
        "id": row["id"],
        "rule_id": row["rule_id"],
        "dataset_id": row["dataset_id"],
        "severity": row["severity"],
        "message": row["message"],
        "observed_value": float(row["observed_value"]),
        "created_at": row["created_at"],
    }


@router.get("/api/datasets/{did}/alerts/rules")
def list_alert_rules(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        ds = conn.execute("SELECT id FROM datasets WHERE id = ?", (did,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = conn.execute("SELECT * FROM alert_rules WHERE dataset_id = ? ORDER BY id ASC", (did,)).fetchall()
        return {"rules": [_row_to_rule(r) for r in rows]}
    finally:
        conn.close()


@router.post("/api/datasets/{did}/alerts/rules", status_code=201)
def create_alert_rule(did: int, payload: AlertRuleCreate) -> dict[str, Any]:
    init_db()
    op = payload.operator.strip().lower()
    if op not in _VALID_OPS:
        raise HTTPException(status_code=400, detail=f"Invalid operator: {op}")
    sev = payload.severity.strip().lower()
    if sev not in _VALID_SEVERITIES:
        raise HTTPException(status_code=400, detail=f"Invalid severity: {sev}")
    conn = get_conn()
    try:
        ds = conn.execute("SELECT id FROM datasets WHERE id = ?", (did,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        now = utc_now()
        cur = conn.execute(
            "INSERT INTO alert_rules (dataset_id, name, metric_field, operator, threshold, severity, enabled, created_at) "
            "VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
            (did, payload.name.strip(), payload.metric_field.strip(), op, float(payload.threshold), sev, now),
        )
        rid = cur.lastrowid
        conn.commit()
        row = conn.execute("SELECT * FROM alert_rules WHERE id = ?", (rid,)).fetchone()
        return {"rule": _row_to_rule(row)}
    finally:
        conn.close()


@router.patch("/api/alerts/rules/{rid}/toggle")
def toggle_alert_rule(rid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        row = conn.execute("SELECT * FROM alert_rules WHERE id = ?", (rid,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Alert rule not found")
        new_val = 0 if row["enabled"] else 1
        conn.execute("UPDATE alert_rules SET enabled = ? WHERE id = ?", (new_val, rid))
        conn.commit()
        updated = conn.execute("SELECT * FROM alert_rules WHERE id = ?", (rid,)).fetchone()
        return {"rule": _row_to_rule(updated)}
    finally:
        conn.close()


@router.delete("/api/alerts/rules/{rid}")
def delete_alert_rule(rid: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM alert_rules WHERE id = ?", (rid,))
        conn.commit()
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail="Alert rule not found")
        return {"deleted": True, "id": rid}
    finally:
        conn.close()


@router.post("/api/datasets/{did}/alerts/simulate")
def simulate_alerts(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        ds = conn.execute("SELECT * FROM datasets WHERE id = ?", (did,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = json.loads(ds["rows_json"])
        rules = conn.execute(
            "SELECT * FROM alert_rules WHERE dataset_id = ? AND enabled = 1 ORDER BY id ASC", (did,)
        ).fetchall()
        now = utc_now()
        triggered: list[dict[str, Any]] = []
        for rule in rules:
            field = rule["metric_field"]
            op = rule["operator"]
            thr = float(rule["threshold"])
            sev = rule["severity"]
            for idx, r in enumerate(rows):
                raw_v = r.get(field)
                if not isinstance(raw_v, (int, float)):
                    continue
                v = float(raw_v)
                if _compare(v, op, thr):
                    msg = f"[{sev.upper()}] {rule['name']}: {field}={v} ({op} {thr}) at row #{idx}"
                    cur = conn.execute(
                        "INSERT INTO alert_events (rule_id, dataset_id, severity, message, observed_value, created_at) "
                        "VALUES (?, ?, ?, ?, ?, ?)",
                        (rule["id"], did, sev, msg, v, now),
                    )
                    triggered.append({
                        "id": cur.lastrowid,
                        "rule_id": rule["id"],
                        "severity": sev,
                        "message": msg,
                        "observed_value": v,
                    })
                    break
        conn.commit()
        return {
            "dataset_id": did,
            "rules_evaluated": len(rules),
            "triggered_count": len(triggered),
            "events": triggered,
        }
    finally:
        conn.close()


@router.get("/api/datasets/{did}/alerts/events")
def list_alert_events(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        ds = conn.execute("SELECT id FROM datasets WHERE id = ?", (did,)).fetchone()
        if not ds:
            raise HTTPException(status_code=404, detail="Dataset not found")
        rows = conn.execute(
            "SELECT * FROM alert_events WHERE dataset_id = ? ORDER BY id DESC LIMIT 100", (did,)
        ).fetchall()
        return {"events": [_row_to_event(r) for r in rows]}
    finally:
        conn.close()


@router.delete("/api/datasets/{did}/alerts/events")
def ack_alert_events(did: int) -> dict[str, Any]:
    init_db()
    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM alert_events WHERE dataset_id = ?", (did,))
        conn.commit()
        return {"acknowledged": cur.rowcount}
    finally:
        conn.close()
