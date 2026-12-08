from __future__ import annotations

import math
from typing import Any, Dict, List, Optional


def calculate_p95(values: List[float]) -> float:
    if not values:
        return 0.0
    sorted_val = sorted(values)
    index = int(math.ceil(0.95 * len(sorted_val))) - 1
    return float(sorted_val[max(0, index)])

def query_rows(
    rows: List[Dict[str, Any]],
    filter_field: Optional[str] = None,
    filter_op: Optional[str] = None,
    filter_value: Optional[Any] = None,
    sort_by: Optional[str] = None,
    sort_dir: Optional[str] = 'asc',
    limit: Optional[int] = None,
    group_by: Optional[str] = None
) -> Dict[str, Any]:
    filtered = list(rows)
    if filter_field and filter_op and filter_value is not None:
        def check(r):
            v = r.get(filter_field)
            if v is None:
                return False
            target = filter_value
            if isinstance(v, (int, float)) and not isinstance(target, (int, float)):
                try:
                    target = float(target)
                except (ValueError, TypeError):
                    pass
            if filter_op == 'gt': return v > target
            if filter_op == 'gte': return v >= target
            if filter_op == 'lt': return v < target
            if filter_op == 'lte': return v <= target
            if filter_op == 'eq': return str(v) == str(target) if isinstance(target, str) and not isinstance(v, str) else v == target
            if filter_op == 'contains': return str(target).lower() in str(v).lower()
            return True
        filtered = [r for r in filtered if check(r)]

    if sort_by:
        reverse = (sort_dir or 'asc').lower() == 'desc'
        filtered.sort(key=lambda r: (r.get(sort_by) is None, r.get(sort_by)), reverse=reverse)

    if limit is not None and limit > 0:
        filtered = filtered[:limit]

    groups_res = None
    if group_by:
        groups: Dict[str, List[Dict[str, Any]]] = {}
        for r in filtered:
            g_val = str(r.get(group_by, 'unknown'))
            groups.setdefault(g_val, []).append(r)
        groups_res = {}
        for g_val, g_rows in groups.items():
            latencies = [r['latency_ms'] for r in g_rows if 'latency_ms' in r and isinstance(r['latency_ms'], (int, float))]
            groups_res[g_val] = {
                'count': len(g_rows),
                'avg_latency': float(sum(latencies) / len(latencies)) if latencies else 0.0,
                'min_latency': float(min(latencies)) if latencies else 0.0,
                'max_latency': float(max(latencies)) if latencies else 0.0,
                'p95_latency': calculate_p95(latencies)
            }

    return {
        'total_count': len(rows),
        'filtered_count': len(filtered),
        'rows': filtered,
        'groups': groups_res
    }