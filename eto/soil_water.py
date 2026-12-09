"""Soil hydraulic properties and bounded root-zone water balance.

Soil FC/PWP values are loaded directly from the user-supplied thetaFC_WP.xlsx.
The storage model treats water above field-capacity storage as excess water
(runoff/drainage), because the available data do not identify the partition
between surface runoff and deep drainage.
"""
from __future__ import annotations
from functools import lru_cache
from pathlib import Path
from openpyxl import load_workbook

SOURCE_FILE = Path(__file__).resolve().parents[1] / "data" / "thetaFC_WP.xlsx"
SOURCE_SHEET = "Sheet1"

@lru_cache(maxsize=1)
def _load_soils():
    if not SOURCE_FILE.exists():
        raise FileNotFoundError(f"Soil data file not found: {SOURCE_FILE}")
    wb = load_workbook(SOURCE_FILE, data_only=True, read_only=True)
    ws = wb[SOURCE_SHEET]
    rows = list(ws.iter_rows(values_only=True))
    if len(rows) < 3:
        raise ValueError("thetaFC_WP.xlsx must contain FC and PWP rows.")
    names = [x for x in rows[0][1:] if x is not None]
    fc_row = rows[1]
    pwp_row = rows[2]
    result = {}
    for i, name in enumerate(names, start=1):
        fc = fc_row[i] if i < len(fc_row) else None
        pwp = pwp_row[i] if i < len(pwp_row) else None
        if fc is None or pwp is None:
            continue
        result[str(name).strip()] = {"fc": float(fc), "pwp": float(pwp)}
    if not result:
        raise ValueError("No soil FC/PWP values found in thetaFC_WP.xlsx.")
    return result

def list_soils():
    return [
        {"soil_type": name, "fc": round(v["fc"], 4), "pwp": round(v["pwp"], 4),
         "fc_percent": round(v["fc"]*100, 2), "pwp_percent": round(v["pwp"]*100, 2)}
        for name, v in _load_soils().items()
    ]

def get_soil(soil_type: str):
    key = str(soil_type).strip().lower()
    for name, v in _load_soils().items():
        if name.lower() == key:
            return {"soil_type": name, **v}
    raise ValueError(
        f"Soil type '{soil_type}' is not in thetaFC_WP.xlsx. "
        "Use /soils to see available soil types."
    )

def storage_limits(soil_type: str, root_depth_m: float):
    soil = get_soil(soil_type)
    z_cm = max(float(root_depth_m), 0.0) * 100.0
    sfc = 10.0 * soil["fc"] * z_cm
    spwp = 10.0 * soil["pwp"] * z_cm
    return {
        **soil,
        "root_depth_m": float(root_depth_m),
        "root_depth_cm": z_cm,
        "sfc_mm": sfc,
        "spwp_mm": spwp,
        "taw_mm": max(0.0, sfc - spwp),
    }

def calculate_storage(root_depth, sensor_depths, vmc):
    """Calculate initial root-zone water storage from VMC sensors.

    Sensor depths and root depth are supplied in cm; VMC is supplied in %.
    The midpoint method assigns each sensor a representative soil layer.
    The final sensor represents the remaining layer down to the root-zone
    bottom, which is the same convention used by the original calculator.

    Returns:
        (storage_mm, layer_thickness_cm)
    """
    import numpy as np

    root_depth = float(root_depth)
    sensor_depths = np.asarray(sensor_depths, dtype=float)
    vmc = np.asarray(vmc, dtype=float)

    if len(sensor_depths) != len(vmc):
        raise ValueError("Sensor depths and VMC values must have the same length.")
    if len(sensor_depths) == 0:
        raise ValueError("At least one sensor is required.")
    if root_depth <= 0:
        raise ValueError("Root-zone depth must be greater than zero.")
    if np.any(sensor_depths <= 0) or np.any(np.diff(sensor_depths) <= 0):
        raise ValueError("Sensor depths must be positive and in increasing order.")
    if sensor_depths[-1] > root_depth:
        raise ValueError("Sensor depth cannot exceed root-zone depth.")
    if np.any(vmc < 0):
        raise ValueError("VMC cannot be negative.")

    boundaries = np.r_[
        0,
        (sensor_depths[:-1] + sensor_depths[1:]) / 2,
        root_depth,
    ]
    layer_thickness = np.diff(boundaries)

    # VMC is %, thickness is cm:
    # water depth (cm) = theta * thickness
    # convert cm water to mm water by multiplying by 10.
    storage_mm = 0.1 * np.sum(vmc * layer_thickness)

    return float(storage_mm), layer_thickness.tolist()


def calculate_bounded_water_balance(initial_storage, rows, soil_type,
                                    depletion_fraction=0.5,
                                    root_depth_key="daily_root_depth_m",
                                    etc_key="etc_mm_day"):
    """Daily soil-water balance with a physical upper storage limit.

    The model treats forecast rainfall as effective rainfall because a
    separate infiltration/runoff model has not been supplied:

        P_effective = P

    Daily water balance:

        Delta S = P_effective - ETc
        S_raw   = S_prev + Delta S

    If S_raw > Sfc, the excess is runoff/deep-drainage (combined) and
    storage is capped at Sfc.

    Sfc is storage at field capacity and Spwp is storage at permanent wilting point.
    The allowable minimum storage threshold uses the FAO adjustment for
    depletion fraction. The crop-table value is p_table22 (the value listed
    for ETc approximately 5 mm/day). For each day:

        DF_adjusted = p_table22 + 0.04 * (5 - ETc)
        DF_adjusted is limited to 0.1 <= DF_adjusted <= 0.8
        Smin = Sfc - (Sfc - Spwp) * DF_adjusted

    Therefore:

        S1 = min(Sfc, S_raw)

    and:

        excess  = max(0, S_raw - Sfc)
        deficit = max(0, Smin - S_raw)

    A change in root-zone depth can itself reduce the available storage
    capacity. If the previous storage is already above the new Sfc, that
    reduction is reported separately as capacity_adjustment_mm and is not
    subtracted from rainfall.
    """
    s = float(initial_storage)
    out = []
    cumulative_excess = 0.0
    cumulative_deficit = 0.0
    cumulative_capacity_adjustment = 0.0

    for row in rows:
        p = max(0.0, float(row.get("rainfall_mm", 0.0) or 0.0))
        etc = row.get(etc_key)
        etc = 0.0 if etc is None else max(0.0, float(etc))
        rd = row.get(root_depth_key)
        rd = 0.0 if rd is None else max(0.0, float(rd))
        lim = storage_limits(soil_type, rd)

        # A shrinking root zone can lower Sfc before today's rainfall/ETc
        # are applied. This is a capacity change, not rainfall loss.
        capacity_adjustment = max(0.0, s - lim["sfc_mm"])
        if capacity_adjustment:
            s = lim["sfc_mm"]

        effective_p = p
        delta = effective_p - etc
        raw = s + delta

        sfc = lim["sfc_mm"]
        spwp = lim["spwp_mm"]
        p_table22 = float(depletion_fraction)
        # FAO provision: adjust the Table-22 depletion fraction for the
        # actual daily ETc. p_table22 is the crop value supplied for
        # ETc ~= 5 mm/day. The adjusted fraction is limited to 0.1-0.8.
        df = p_table22 + 0.04 * (5.0 - etc)
        df = min(0.8, max(0.1, df))
        smin_threshold = sfc - (sfc - spwp) * df
        excess = max(0.0, raw - sfc)
        deficit = max(0.0, smin_threshold - raw)

        # Do NOT force storage upward to the threshold. It is only a deficit threshold.
        # not a source of water. Only the upper physical storage limit is
        # imposed here.
        final = min(raw, sfc)

        cumulative_excess += excess
        cumulative_deficit += deficit
        cumulative_capacity_adjustment += capacity_adjustment

        out.append({
            "storage_initial_mm": round(s, 3),
            "rainfall_mm": round(p, 3),
            "effective_rainfall_mm": round(effective_p, 3),
            "etc_mm_day": round(etc, 3),
            "delta_storage_mm": round(final - s, 3),
            "storage_raw_mm": round(raw, 3),
            "storage_final_mm": round(final, 3),
            "sfc_mm": round(sfc, 3),
            "spwp_mm": round(spwp, 3),
            "smin_mm": round(smin_threshold, 3),
            "depletion_fraction": round(df, 4),
            "depletion_fraction_table22": round(p_table22, 4),
            "depletion_fraction_adjusted": round(df, 4),
            "depletion_fraction_adjustment_formula": "DF = clamp(DF_Table22 + 0.04 × (5 − ETc), 0.1, 0.8)",
            "taw_mm": round(lim["taw_mm"], 3),
            "excess_water_mm": round(excess, 3),
            "runoff_drainage_mm": round(excess, 3),
            "soil_water_deficit_mm": round(deficit, 3),
            "capacity_adjustment_mm": round(capacity_adjustment, 3),
            "root_depth_m": round(rd, 4),
            "fc": lim["fc"],
            "pwp": lim["pwp"],
            "cumulative_excess_mm": round(cumulative_excess, 3),
            "cumulative_deficit_mm": round(cumulative_deficit, 3),
            "cumulative_capacity_adjustment_mm": round(cumulative_capacity_adjustment, 3),
        })
        s = final

    return out

