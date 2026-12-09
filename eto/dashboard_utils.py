from __future__ import annotations
from typing import Iterable, Optional

def _values(rows, key):
    return [(r[key], r) for r in rows if r.get(key) is not None]

def summarize(rows, key: str):
    vals = _values(rows, key)
    if not vals:
        return {"average": None, "maximum": None, "maximum_date": None, "minimum": None, "minimum_date": None, "total": None}
    nums = [float(v) for v, _ in vals]
    max_v, max_row = max(vals, key=lambda x: float(x[0]))
    min_v, min_row = min(vals, key=lambda x: float(x[0]))
    return {
        "average": round(sum(nums) / len(nums), 3),
        "maximum": round(float(max_v), 3),
        "maximum_date": str(max_row.get("date")),
        "minimum": round(float(min_v), 3),
        "minimum_date": str(min_row.get("date")),
        "total": round(sum(nums), 3),
    }

def add_summaries(rows):
    return {
        "selected": summarize(rows, "eto_mm_day"),
        "hargreaves_samani": summarize(rows, "hargreaves_samani_eto_mm_day"),
        "penman_monteith": summarize(rows, "penman_monteith_eto_mm_day"),
    }

def add_etc_summaries(rows):
    return {
        "selected": summarize(rows, "etc_mm_day"),
        "hargreaves_samani": summarize(rows, "etc_hs_mm_day"),
        "penman_monteith": summarize(rows, "etc_pm_mm_day"),
    }
