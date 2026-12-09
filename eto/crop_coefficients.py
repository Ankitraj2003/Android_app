"""Crop Kc catalog loaded directly from Crop_Data_Self.xlsx / RD_Df_Kc."""
from __future__ import annotations
from dataclasses import dataclass, asdict
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any
import math
from openpyxl import load_workbook

SOURCE_FILE = Path(__file__).resolve().parents[1] / "data" / "Crop_Data_Self.xlsx"
SOURCE_SHEET = "RD_Df_Kc"
SOURCE_LABEL = "Crop_Data_Self.xlsx — RD_Df_Kc"

@dataclass(frozen=True)
class CropProfile:
    name: str
    root_depth_m: float | None
    depletion_fraction: float | None
    kc_ini: float | None
    kc_mid: float | None
    kc_end: float | None
    max_crop_height_m: float | None
    lini: Any
    ldev: Any
    lmid: Any
    lend: Any
    total_days: Any
    plant_date: Any
    region: Any

    @property
    def stage_days(self):
        return (self.lini, self.ldev, self.lmid, self.lend)

    @property
    def stage_lengths_complete(self):
        return all(_positive_number(x) for x in self.stage_days)

    @property
    def kc_complete(self):
        return all(_finite_number(x) for x in (self.kc_ini, self.kc_mid, self.kc_end))

def _finite_number(v):
    return isinstance(v, (int, float)) and math.isfinite(float(v))

def _positive_number(v):
    return _finite_number(v) and float(v) > 0

def _clean(v):
    if isinstance(v, str):
        v = v.replace("\xa0", " ").strip()
        return v if v else None
    return v

@lru_cache(maxsize=1)
def _load_profiles():
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(f"Crop data file not found: {SOURCE_FILE}")
    wb = load_workbook(SOURCE_FILE, data_only=True, read_only=True)
    if SOURCE_SHEET not in wb.sheetnames:
        raise ValueError(f"Required sheet '{SOURCE_SHEET}' not found in Crop_Data_Self.xlsx.")
    ws = wb[SOURCE_SHEET]
    headers = [_clean(c.value) for c in next(ws.iter_rows(min_row=1, max_row=1))]
    index = {str(h).strip().lower(): i for i, h in enumerate(headers) if h is not None}
    required = ["crop", "avg max root depth(m)", "depletion fraction(for et = 5 mm/day)",
                "kc ini", "kc mid", "kc end", "maximum crop height (h) (m)",
                "lini", "ldev", "lmid", "lend", "total", "plant date", "region"]
    missing = [h for h in required if h not in index]
    if missing:
        raise ValueError(f"Missing required columns in {SOURCE_SHEET}: {missing}")
    profiles=[]
    for row in ws.iter_rows(min_row=2, values_only=True):
        name=_clean(row[index["crop"]])
        if not name: continue
        profiles.append(CropProfile(
            str(name), _clean(row[index["avg max root depth(m)"]]),
            _clean(row[index["depletion fraction(for et = 5 mm/day)"]]),
            _clean(row[index["kc ini"]]), _clean(row[index["kc mid"]]), _clean(row[index["kc end"]]),
            _clean(row[index["maximum crop height (h) (m)"]]),
            _clean(row[index["lini"]]), _clean(row[index["ldev"]]), _clean(row[index["lmid"]]),
            _clean(row[index["lend"]]), _clean(row[index["total"]]), _clean(row[index["plant date"]]),
            _clean(row[index["region"]])))
    return tuple(profiles)

def _norm(s):
    return " ".join(str(s).replace("\xa0", " ").strip().lower().split())

def list_crops():
    return [asdict(c) for c in _load_profiles()]

def find_crop(name: str):
    key=_norm(name)
    exact=[c for c in _load_profiles() if _norm(c.name)==key]
    if exact: return exact[0]
    matches=[c for c in _load_profiles() if key in _norm(c.name)]
    if len(matches)==1: return matches[0]
    raise ValueError(f"Crop '{name}' is not in {SOURCE_LABEL}. Use /crops to see all available crops.")

def _stage_days(c):
    if not c.stage_lengths_complete:
        missing=[label for label,value in zip(("Lini","Ldev","Lmid","Lend"),c.stage_days)
                 if not _positive_number(value)]
        raise ValueError(f"{c.name}: stage length(s) {', '.join(missing)} are missing or non-numeric in RD_Df_Kc. Daily Kc cannot be derived without inventing stage lengths.")
    return tuple(float(x) for x in c.stage_days)

def _segment_kc(day_in_crop, c):
    if not c.kc_complete:
        raise ValueError(f"{c.name}: one or more Kc values are missing in RD_Df_Kc.")
    ini,dev,mid,late=_stage_days(c)
    total=ini+dev+mid+late
    # After the tabulated crop-growth period, keep Kc at the late-season/end value.
    # This avoids dropping Kc to null for forecasts that extend beyond Total days.
    if day_in_crop < 1:
        return float(c.kc_ini),"initial"
    if day_in_crop > total:
        return float(c.kc_end),"late-season-constant"
    if day_in_crop<=ini:
        return float(c.kc_ini),"initial"
    d=day_in_crop-ini
    if d<=dev:
        return float(c.kc_ini)+(d/dev)*(float(c.kc_mid)-float(c.kc_ini)),"development"
    d-=dev
    if d<=mid:
        return float(c.kc_mid),"mid-season"
    d-=mid
    return float(c.kc_mid)+(d/late)*(float(c.kc_end)-float(c.kc_mid)),"late-season"


def _root_depth_for_day(day_in_crop, c):
    """Calculate daily root depth with sowing day as Day 0.

    Root development does not occur during the Day 0 -> Day 1 interval.
    Therefore, if root depth reaches its maximum at the end of Lini + Ldev,
    the available development interval is (development_end - 1) days.
    Example: development_end=100 and crop_day=40 gives progress=(40-1)/(100-1).
    After development_end, root depth remains at the maximum.
    """
    if not _finite_number(c.root_depth_m):
        return None
    if not c.stage_lengths_complete:
        return None
    ini, dev, _, _ = _stage_days(c)
    development_end = ini + dev
    if development_end <= 1:
        return float(c.root_depth_m) if float(day_in_crop) >= development_end else 0.0

    day = float(day_in_crop)
    # No root development from sowing (Day 0) through Day 1.
    development_progress_day = max(0.0, day - 1.0)
    effective_development_days = float(development_end - 1)
    progress = min(development_progress_day / effective_development_days, 1.0)
    return round(float(c.root_depth_m) * progress, 4)

def kc_for_date(crop: str, sowing_date: date, target_date: date):
    c=find_crop(crop)
    # Crop-day convention: sowing date is Day 0.
    day=(target_date-sowing_date).days
    kc,stage=_segment_kc(day,c)
    total=sum(float(x) for x in c.stage_days) if c.stage_lengths_complete else c.total_days
    return {"crop":c.name,"sowing_date":sowing_date,"target_date":target_date,"crop_day":day,
            "kc":None if kc is None else round(float(kc),4),"growth_stage":stage,
            "kc_ini":c.kc_ini,"kc_mid":c.kc_mid,"kc_end":c.kc_end,
            "stage_days":list(c.stage_days),"season_length_days":total,"source":SOURCE_LABEL,
            "source_url":"","standard_conditions":"Values and stage lengths taken directly from the user-supplied RD_Df_Kc sheet.",
            "root_depth_m":c.root_depth_m,"daily_root_depth_m":_root_depth_for_day(day, c),
            "root_depth_basis":"Sowing Day = 0; no root growth from Day 0 to Day 1; root depth uses (Crop Day - 1)/(Lini + Ldev - 1) until maximum, then remains constant",
            "root_depth_development_end_day":(float(c.lini)+float(c.ldev) if c.stage_lengths_complete else None),
            "depletion_fraction":c.depletion_fraction,
            "max_crop_height_m":c.max_crop_height_m,"plant_date":c.plant_date,"region":c.region,
            "stage_lengths_complete":c.stage_lengths_complete,"kc_values_complete":c.kc_complete}
