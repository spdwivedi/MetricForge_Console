from fastapi import APIRouter, HTTPException
from typing import List, Dict, Any
import json
from app.db import get_conn, init_db

transformer_router = APIRouter()
presets: Dict[str, List[Dict[str, Any]]] = {}

def _safe_compare(op: str, a: Any, b: Any) -> bool:
    if op == 'contains':
        if a is None or b is None:
            return False
        return str(b) in str(a)
    if op not in ('gt', 'gte', 'lt', 'lte', 'eq'):
        return True
    if a is None or b is None:
        return (a is None and b is None) if op == 'eq' else False
    try:
        va, vb = float(a), float(b)
    except (ValueError, TypeError):
        va, vb = str(a), str(b)
    if op == 'gt':
        return va > vb
    if op == 'gte':
        return va >= vb
    if op == 'lt':
        return va < vb
    if op == 'lte':
        return va <= vb
    if op == 'eq':
        return va == vb
    return True

def query_rows(rows, filter_field=None, filter_op=None, filter_value=None, sort_by=None, sort_dir='asc', limit=None, group_by=None):
    filtered = rows
    if filter_field and filter_op and filter_value is not None:
        filtered = [r for r in rows if _safe_compare(filter_op, r.get(filter_field), filter_value)]
    if sort_by:
        filtered.sort(key=lambda x: x.get(sort_by, 0), reverse=(sort_dir == 'desc'))
    if limit:
        filtered = filtered[:limit]
    groups_res = {}
    if group_by:
        for r in filtered:
            val = r.get(group_by)
            if val not in groups_res: groups_res[val] = {'count': 0, 'latencies': []}
            groups_res[val]['count'] += 1
            if 'latency_ms' in r: groups_res[val]['latencies'].append(r['latency_ms'])
        for k, v in groups_res.items():
            lats = v['latencies']
            v.update({'avg_latency': sum(lats)/len(lats) if lats else 0, 'min_latency': min(lats) if lats else 0, 'max_latency': max(lats) if lats else 0, 'p95_latency': sorted(lats)[int(len(lats)*0.95)] if lats else 0})
            del v['latencies']
    return {'total_count': len(rows), 'filtered_count': len(filtered), 'rows': filtered, 'groups': groups_res}

@transformer_router.post("/api/datasets/{did}/transform")
def transform_dataset(did: str, payload: Dict[str, Any]):
    init_db()
    conn = get_conn()
    cursor = conn.cursor()
    cursor.execute("SELECT rows_json FROM datasets WHERE id = ?", (did,))
    row = cursor.fetchone()
    if not row: raise HTTPException(status_code=404)
    rows = json.loads(row[0])
    steps = payload.get('steps', [])
    transformed = rows
    for step in steps:
        op = step.get('op') or step.get('step')
        if op == 'clamp_outliers':
            field = step.get('field', 'latency_ms')
            for r in transformed:
                r[field] = max(step.get('min_val', 0), min(r.get(field, 0), step.get('max_val', 500)))
        elif op == 'normalize_0_1': transformed = [{'latency_ms': r.get('latency_ms', 0)/1000} for r in transformed]
        elif op == 'scale_multiply': transformed = [{'latency_ms': r.get('latency_ms', 0) * step.get('factor', 1)} for r in transformed]
        elif op == 'deduplicate': transformed = list({r['id']: r for r in transformed}.values())
        elif op == 'compute_sla_flag': [r.update({'sla_ok': r.get('latency_ms', 0) < 500}) for r in transformed]
    if payload.get('commit'):
        cursor.execute("UPDATE datasets SET rows_json = ? WHERE id = ?", (json.dumps(transformed), did))
        conn.commit()
    conn.close()
    return {'dataset_id': did, 'rows': transformed, 'count': len(transformed)}

@transformer_router.get("/api/datasets/{did}/presets")
def get_presets(did: str):
    return {'presets': presets.get(did, [])}

@transformer_router.post("/api/datasets/{did}/presets")
def save_preset(did: str, payload: Dict[str, Any]):
    if did not in presets: presets[did] = []
    presets[did].append(payload)
    return {'status': 'saved'}