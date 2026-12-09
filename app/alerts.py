from fastapi import APIRouter, HTTPException, Depends, Query
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import uuid

router = APIRouter(prefix="/api", tags=["alerts"])

# In-memory / mock database store for alert rules and alert events if no DB session is injected,
# supporting both unit testing and dynamic dataset evaluation.

ALERT_RULES_DB: Dict[str, Dict[str, Any]] = {}
ALERT_EVENTS_DB: Dict[str, Dict[str, Any]] = {}

class AlertRuleCreate(BaseModel):
    name: str
    metric_field: str
    operator: str  # e.g., '>', '>=', '<', '<=', '==', '!='
    threshold: float
    severity: str = "warning" # info, warning, critical

class AlertRuleResponse(BaseModel):
    id: str
    dataset_id: str
    name: str
    metric_field: str
    operator: str
    threshold: float
    severity: str
    enabled: bool = True
    created_at: str

class AlertEventResponse(BaseModel):
    id: str
    dataset_id: str
    rule_id: str
    rule_name: str
    severity: str
    message: str
    triggered_value: float
    timestamp: str
    acknowledged: bool = False

@router.get("/datasets/{did}/alerts/rules", response_model=List[AlertRuleResponse])
async def get_alert_rules(did: str):
    return [rule for rule in ALERT_RULES_DB.values() if rule["dataset_id"] == did]

@router.post("/datasets/{did}/alerts/rules", response_model=AlertRuleResponse)
async def create_alert_rule(did: str, rule: AlertRuleCreate):
    rule_id = str(uuid.uuid4())
    rule_data = {
        "id": rule_id,
        "dataset_id": did,
        "name": rule.name,
        "metric_field": rule.metric_field,
        "operator": rule.operator,
        "threshold": rule.threshold,
        "severity": rule.severity,
        "enabled": True,
        "created_at": datetime.utcnow().isoformat()
    }
    ALERT_RULES_DB[rule_id] = rule_data
    return rule_data

@router.patch("/alerts/rules/{rid}/toggle", response_model=AlertRuleResponse)
async def toggle_alert_rule(rid: str):
    if rid not in ALERT_RULES_DB:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    rule = ALERT_RULES_DB[rid]
    rule["enabled"] = not rule["enabled"]
    return rule

@router.delete("/alerts/rules/{rid}")
async def delete_alert_rule(rid: str):
    if rid not in ALERT_RULES_DB:
        raise HTTPException(status_code=404, detail="Alert rule not found")
    del ALERT_RULES_DB[rid]
    return {"message": "Rule deleted successfully", "id": rid}

@router.post("/datasets/{did}/alerts/simulate")
async def simulate_alerts(did: str, sample_data: Optional[List[Dict[str, Any]]] = None):
    rules = [r for r in ALERT_RULES_DB.values() if r["dataset_id"] == did and r.get("enabled", True)]
    
    # Default sample data if not provided
    if sample_data is None:
        sample_data = [
            {"cpu_usage": 92.5, "memory_usage": 75.0, "latency": 150.0},
            {"cpu_usage": 45.0, "memory_usage": 95.0, "latency": 450.0},
            {"cpu_usage": 88.0, "memory_usage": 60.0, "latency": 20.0}
        ]
    
    triggered_events = []
    
    for row in sample_data:
        for rule in rules:
            field = rule["metric_field"]
            if field in row:
                val = float(row[field])
                thresh = float(rule["threshold"])
                op = rule["operator"]
                triggered = False
                
                if op == ">" and val > thresh:
                    triggered = True
                elif op == ">=" and val >= thresh:
                    triggered = True
                elif op == "<" and val < thresh:
                    triggered = True
                elif op == "<=" and val <= thresh:
                    triggered = True
                elif op in ["==", "="] and val == thresh:
                    triggered = True
                elif op == "!=" and val != thresh:
                    triggered = True

                if triggered:
                    event_id = str(uuid.uuid4())
                    event_data = {
                        "id": event_id,
                        "dataset_id": did,
                        "rule_id": rule["id"],
                        "rule_name": rule["name"],
                        "severity": rule["severity"],
                        "message": f"Rule '{rule['name']}' triggered on field '{field}': {val} {op} {thresh}",
                        "triggered_value": val,
                        "timestamp": datetime.utcnow().isoformat(),
                        "acknowledged": False
                    }
                    ALERT_EVENTS_DB[event_id] = event_data
                    triggered_events.append(event_data)
                    
    return {
        "dataset_id": did,
        "rules_evaluated": len(rules),
        "events_generated": len(triggered_events),
        "events": triggered_events
    }

@router.get("/datasets/{did}/alerts/events", response_model=List[AlertEventResponse])
async def get_alert_events(did: str):
    return [ev for ev in ALERT_EVENTS_DB.values() if ev["dataset_id"] == did]

@router.delete("/datasets/{did}/alerts/events")
async def clear_alert_events(did: str):
    to_delete = [ev_id for ev_id, ev in ALERT_EVENTS_DB.items() if ev["dataset_id"] == did]
    for ev_id in to_delete:
        del ALERT_EVENTS_DB[ev_id]
    return {"message": "Alert events cleared", "count": len(to_delete)}