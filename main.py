from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, StreamingResponse

from eto.hargreaves import calculate_eto as calculate_hargreaves
from eto.penman_monteith import (
    calculate_eto as calculate_penman_monteith,
    atmospheric_pressure_from_elevation,
)
from models.schemas import ForecastResponse
from services.geocoding import geocode_location
from services.weather import get_daily_forecast
from services.excel_export import create_forecast_excel, create_etc_forecast_excel
from eto.crop_coefficients import list_crops, find_crop, kc_for_date, SOURCE_LABEL
from eto.dashboard_utils import add_summaries, add_etc_summaries
from models.schemas import ETcForecastResponse
from eto.soil_water import list_soils, get_soil, calculate_storage, calculate_bounded_water_balance, storage_limits

app = FastAPI(
    title="Real-Time ETo Forecasting System",
    version="6.2.0",
    description="7-day reference evapotranspiration forecasting using Hargreaves-Samani or FAO-56 Penman-Monteith."
)

METHODS = {"hargreaves-samani", "penman-monteith"}
RS_COEFFICIENTS = {"interior": 0.16, "coastal": 0.19}


def _get_forecast(
    location: str | None,
    start_date: date,
    method: str = "hargreaves-samani",
    rs_area: str = "interior",
    latitude: float | None = None,
    longitude: float | None = None,
):
    method = method.strip().lower()
    if method not in METHODS:
        raise HTTPException(400, "Method must be 'hargreaves-samani' or 'penman-monteith'.")
    rs_area = rs_area.strip().lower()
    if rs_area not in RS_COEFFICIENTS:
        raise HTTPException(400, "rs_area must be 'interior' or 'coastal'.")
    k_rs = RS_COEFFICIENTS[rs_area]
    today = date.today()
    latest = today + timedelta(days=9)
    if start_date < today:
        raise HTTPException(400, "For forecast mode, select today or a future date.")
    if start_date > latest:
        raise HTTPException(400, f"Start date must be between {today.isoformat()} and {latest.isoformat()}.")
    try:
        if latitude is not None or longitude is not None:
            if latitude is None or longitude is None:
                raise ValueError("Provide both latitude and longitude.")
            if not (-90.0 <= float(latitude) <= 90.0):
                raise ValueError("Latitude must be between -90 and 90 degrees.")
            if not (-180.0 <= float(longitude) <= 180.0):
                raise ValueError("Longitude must be between -180 and 180 degrees.")
            place = {
                "name": f"{float(latitude):.5f}, {float(longitude):.5f}",
                "country": None,
                "timezone": None,
                "latitude": float(latitude),
                "longitude": float(longitude),
                "elevation_m": 0.0,
            }
        else:
            if not location or not location.strip():
                raise ValueError("Provide a location name or latitude and longitude.")
            place = geocode_location(location)

        weather = get_daily_forecast(
            place["latitude"], place["longitude"], start_date, days=7
        )
        # In coordinate mode, Open-Meteo supplies elevation/timezone in the
        # forecast response. Use it for the pressure calculation.
        if weather:
            if latitude is not None and longitude is not None:
                place["elevation_m"] = float(weather[0].get("elevation_m", 0.0) or 0.0)
                place["timezone"] = weather[0].get("timezone")
        results = []
        for row in weather:
            hs = calculate_hargreaves(place["latitude"], row["day_of_year"], row["tmax"], row["tmin"])
            pm = calculate_penman_monteith(
                place["latitude"], row["day_of_year"], row["tmax"], row["tmin"],
                row["rh_mean"], row["wind_speed_2m"],
                k_rs, place.get("elevation_m", 0.0)
            )
            results.append({
                "date": row["date"], "day_of_year": row["day_of_year"],
                "tmax_c": round(row["tmax"], 2), "tmin_c": round(row["tmin"], 2),
                "tmean_c": round((row["tmax"] + row["tmin"]) / 2, 2),
                "rh_mean_pct": round(row["rh_mean"], 2),
                "wind_speed_2m_m_s": round(row["wind_speed_2m"], 3),
                "solar_radiation_mj_m2_day": round(pm["rs"], 3),
                "pressure_kpa": round(pm["pressure_kpa"], 3),
                "ra_mj_m2_day": round(hs["ra"], 3),
                "hargreaves_samani_eto_mm_day": round(hs["eto"], 3),
                "penman_monteith_eto_mm_day": round(pm["eto"], 3),
                "eto_mm_day": round(hs["eto"] if method == "hargreaves-samani" else pm["eto"], 3),
                "selected_method": "Hargreaves-Samani" if method == "hargreaves-samani" else "FAO-56 Penman-Monteith",
                "pm_net_radiation_mj_m2_day": round(pm["rn"], 3),
                "pm_vapor_pressure_deficit_kpa": round(pm["es"] - pm["ea"], 4),
                "pm_actual_vapor_pressure_kpa": round(pm["ea"], 4),
                "pm_wind_speed_2m_m_s": round(pm["u2"], 3),
                "rainfall_mm": round(row["rainfall_mm"], 2),
                "rainfall_cm": round(row["rainfall_mm"] / 10.0, 3),
            })
        return {
            "location_input": location if location else f"{place['latitude']:.5f}, {place['longitude']:.5f}", "resolved_location": place["name"],
            "country": place.get("country"), "timezone": place.get("timezone"),
            "latitude": place["latitude"], "longitude": place["longitude"],
            "elevation_m": round(place.get("elevation_m", 0.0), 2),
            "rs_area": rs_area,
            "k_rs": k_rs,
            "method": "Hargreaves-Samani" if method == "hargreaves-samani" else "FAO-56 Penman-Monteith",
            "weather_source": "Open-Meteo Forecast API; pressure and Rs calculated from supplied formulas", "forecast_days": len(results),
            "forecast": results,
            "summary": add_summaries(results),
        }
    except HTTPException:
        raise
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    except Exception as exc:
        raise HTTPException(502, f"External data service error: {exc}")


def _get_etc_forecast(location: str | None, crop: str, sowing_date: date, start_date: date, method: str = "hargreaves-samani",
                      root_depth: float | None = None, sensor_depths: str | None = None, vmc: str | None = None, rs_area: str = "interior", soil_type: str | None = None, latitude: float | None = None, longitude: float | None = None):
    data = _get_forecast(location, start_date, method, rs_area, latitude, longitude)
    try:
        profile = find_crop(crop)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    results=[]
    for row in data["forecast"]:
        target=date.fromisoformat(str(row["date"]))
        k=kc_for_date(profile.name, sowing_date, target)
        etc = None if k["kc"] is None else round(row["eto_mm_day"] * k["kc"], 3)
        etc_hs = None if k["kc"] is None else round(row["hargreaves_samani_eto_mm_day"] * k["kc"], 3)
        etc_pm = None if k["kc"] is None else round(row["penman_monteith_eto_mm_day"] * k["kc"], 3)
        results.append({**row,
            "crop":profile.name,"sowing_date":sowing_date,"crop_day":k["crop_day"],
            "growth_stage":k["growth_stage"],"kc":k["kc"],
            "daily_root_depth_m":k.get("daily_root_depth_m"),
            "root_depth_basis":k.get("root_depth_basis"),
            "root_depth_development_end_day":k.get("root_depth_development_end_day"),
            "etc_mm_day":etc,
            "etc_hs_mm_day":etc_hs,"etc_pm_mm_day":etc_pm,
            "kc_source":k["source"]})
    storage_info = None
    if root_depth is not None or sensor_depths is not None or vmc is not None:
        if root_depth is None or not sensor_depths or not vmc:
            raise HTTPException(400, "Provide root depth, sensor depths, and VMC values together.")
        try:
            input_depths = [float(x.strip()) for x in sensor_depths.split(",") if x.strip()]
            input_vmcs = [float(x.strip()) for x in vmc.split(",") if x.strip()]
            if len(input_depths) != len(input_vmcs):
                raise ValueError("Sensor depths and VMC values must have the same length.")

            # S0 must represent only the part of the soil profile currently
            # occupied by the crop root system. Sensors deeper than the
            # crop's current daily root depth are not used.
            initial_root_depth_m = next(
                (float(x["daily_root_depth_m"]) for x in results
                 if x.get("daily_root_depth_m") is not None and float(x["daily_root_depth_m"]) > 0),
                None,
            )
            if initial_root_depth_m is None:
                raise ValueError("Current crop root depth is unavailable for initial soil storage.")

            initial_root_depth_cm = initial_root_depth_m * 100.0
            used = [
                (d, v) for d, v in zip(input_depths, input_vmcs)
                if d <= initial_root_depth_cm
            ]
            if not used:
                # When the developing root zone is shallower than the first
                # sensor, use the first sensor depth and its VMC as the
                # representative initial profile until the root reaches it.
                depths = [input_depths[0]]
                vmcs = [input_vmcs[0]]
                initial_storage, layers = calculate_storage(
                    depths[0], depths, vmcs
                )
                initial_storage_reference_depth_cm = depths[0]
            else:
                depths = [d for d, _ in used]
                vmcs = [v for _, v in used]
                initial_storage, layers = calculate_storage(
                    initial_root_depth_cm, depths, vmcs
                )
                initial_storage_reference_depth_cm = initial_root_depth_cm
        except ValueError as exc:
            raise HTTPException(400, str(exc))

        if not soil_type:
            raise HTTPException(400, "Select a soil type before calculating soil-water balance.")
        try:
            get_soil(soil_type)
        except ValueError as exc:
            raise HTTPException(400, str(exc))

        selected_balance = calculate_bounded_water_balance(initial_storage, results, soil_type, depletion_fraction=float(profile.depletion_fraction or 0.5), etc_key="etc_mm_day")
        hs_balance = calculate_bounded_water_balance(initial_storage, results, soil_type, depletion_fraction=float(profile.depletion_fraction or 0.5), etc_key="etc_hs_mm_day")
        pm_balance = calculate_bounded_water_balance(initial_storage, results, soil_type, depletion_fraction=float(profile.depletion_fraction or 0.5), etc_key="etc_pm_mm_day")
        for i, row in enumerate(results):
            b=selected_balance[i]; bh=hs_balance[i]; bp=pm_balance[i]
            row.update({
                "storage_initial_mm": b["storage_initial_mm"],
                "effective_rainfall_mm": b["effective_rainfall_mm"],
                "excess_water_mm": b["excess_water_mm"],
                "capacity_adjustment_mm": b.get("capacity_adjustment_mm", 0.0),
                "runoff_drainage_mm": b["runoff_drainage_mm"],
                "soil_water_deficit_mm": b["soil_water_deficit_mm"],
                "storage_raw_mm": b["storage_raw_mm"],
                "delta_storage_mm": b["delta_storage_mm"],
                "storage_final_mm": b["storage_final_mm"],
                "sfc_mm": b["sfc_mm"], "spwp_mm": b["spwp_mm"], "smin_mm": b["smin_mm"],
                "depletion_fraction": b["depletion_fraction_adjusted"],
                "depletion_fraction_adjusted": b["depletion_fraction_adjusted"],
                "depletion_fraction_table22": b["depletion_fraction_table22"],
                "depletion_fraction_adjustment_formula": b["depletion_fraction_adjustment_formula"],
                "taw_mm": b["taw_mm"],
                "storage_final_hs_mm": bh["storage_final_mm"],
                "storage_final_pm_mm": bp["storage_final_mm"],
                "delta_storage_hs_mm": bh["delta_storage_mm"],
                "delta_storage_pm_mm": bp["delta_storage_mm"],
                "sfc_hs_mm": bh["sfc_mm"], "sfc_pm_mm": bp["sfc_mm"],
            })
        soil=get_soil(soil_type)
        storage_info = {
            "enabled": True, "soil_type": soil["soil_type"], "fc": soil["fc"], "pwp": soil["pwp"],
            "fc_percent": soil["fc"]*100, "pwp_percent": soil["pwp"]*100,
            "root_depth_cm": root_depth,
            "initial_storage_root_depth_cm": round(initial_root_depth_cm, 3),
            "initial_storage_reference_depth_cm": round(initial_storage_reference_depth_cm, 3),
            "depletion_fraction": profile.depletion_fraction,
            "depletion_fraction_table22": profile.depletion_fraction,
            "depletion_fraction_rule": "DF_adjusted = clamp(DF_Table22 + 0.04 × (5 − ETc), 0.1, 0.8)",
            "sensor_depths_cm": depths, "vmc_percent": vmcs,
            "ignored_sensor_depths_cm": [d for d in input_depths if d > initial_root_depth_cm],
            "layer_thickness_cm": layers, "initial_storage_mm": round(initial_storage, 3),
            "selected_final_storage_mm": selected_balance[-1]["storage_final_mm"],
            "selected_total_delta_storage_mm": round(selected_balance[-1]["storage_final_mm"] - initial_storage, 3),
            "selected_total_excess_mm": round(sum(x["excess_water_mm"] for x in selected_balance),3),
            "selected_total_deficit_mm": round(sum(x["soil_water_deficit_mm"] for x in selected_balance),3),
            "selected_total_capacity_adjustment_mm": round(sum(x.get("capacity_adjustment_mm", 0.0) for x in selected_balance),3),
            "balance_equation": "Delta S = P_effective - ETc; S_raw = S_prev + Delta S; S1 = min(Sfc, S_raw); excess above Sfc is runoff/drainage and water below Smin is reported as deficit.",
            "sfc_basis": "Sfc(day) = 10 × FC × daily crop root depth(cm)",
            "spwp_basis": "Spwp(day) = 10 × PWP × daily crop root depth(cm)",
            "smin_basis": "Smin(day) = Sfc(day) - [(Sfc(day) - Spwp(day)) × DF]",
            "depletion_fraction": profile.depletion_fraction,
            "deficit_rule": "If Sraw < Smin, deficit = Smin - Sraw; otherwise deficit = 0",
        }
    return {**{x:data[x] for x in ["location_input","resolved_location","country","timezone","latitude","longitude","elevation_m","rs_area","k_rs","method","weather_source"]},
            "crop":profile.name,"sowing_date":sowing_date,"forecast_start_date":start_date,
            "kc_source":SOURCE_LABEL,
            "kc_source_url":"","forecast_days":len(results),"forecast":results,
            "summary": add_etc_summaries(results), "storage": storage_info,
            "soil": ({"soil_type": storage_info["soil_type"], "fc": storage_info["fc"], "pwp": storage_info["pwp"]} if storage_info else None),
            "crop_profile":{"kc_ini":profile.kc_ini,"kc_mid":profile.kc_mid,"kc_end":profile.kc_end,
                            "stage_days":list(profile.stage_days),"season_length_days":(sum(float(x) for x in profile.stage_days) if profile.stage_lengths_complete else profile.total_days), "root_depth_m":profile.root_depth_m, "root_depth_basis":"Sowing Day = 0; no root growth from Day 0 to Day 1; root depth uses (Crop Day - 1)/(Lini + Ldev - 1) until maximum, then remains constant", "root_depth_development_end_day":(sum(float(x) for x in profile.stage_days[:2]) if profile.stage_lengths_complete else None), "depletion_fraction":profile.depletion_fraction, "max_crop_height_m":profile.max_crop_height_m, "plant_date":profile.plant_date, "region":profile.region, "stage_lengths_complete":profile.stage_lengths_complete, "kc_values_complete":profile.kc_complete}}


@app.get("/", response_class=HTMLResponse)
def home():
    html = (Path(__file__).parent / "templates" / "index.html").read_text(encoding="utf-8")
    return HTMLResponse(html)


@app.get("/soils")
def soils():
    return {"source": "thetaFC_WP.xlsx", "sheet": "Sheet1", "soils": list_soils()}

@app.get("/crops")
def crops():
    return {"source":SOURCE_LABEL, "source_url":"", "sheet":"RD_Df_Kc", "crops":list_crops()}

@app.get("/kc")
def crop_kc(crop: str = Query(..., min_length=2), sowing_date: date = Query(...), target_date: date = Query(...)):
    try:
        return kc_for_date(crop, sowing_date, target_date)
    except ValueError as exc:
        raise HTTPException(400, str(exc))

@app.get("/etc", response_model=ETcForecastResponse)
def etc_forecast(
    location: str | None = Query(None, min_length=2, max_length=100),
    crop: str = Query(..., min_length=2, max_length=80),
    sowing_date: date = Query(...),
    start_date: date = Query(default_factory=date.today),
    method: str = Query("hargreaves-samani"),
    rs_area: str = Query("interior"),
    root_depth: float | None = Query(None, gt=0),
    sensor_depths: str | None = Query(None),
    vmc: str | None = Query(None),
    soil_type: str | None = Query(None),
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
):
    if sowing_date > start_date:
        raise HTTPException(400, "Sowing date cannot be after the forecast start date.")
    return _get_etc_forecast(location, crop, sowing_date, start_date, method, root_depth, sensor_depths, vmc, rs_area, soil_type, latitude, longitude)

@app.get("/etc/excel")
def etc_excel(
    location: str | None = Query(None, min_length=2, max_length=100),
    crop: str = Query(..., min_length=2, max_length=80),
    sowing_date: date = Query(...),
    start_date: date = Query(default_factory=date.today),
    method: str = Query("hargreaves-samani"),
    rs_area: str = Query("interior"),
    root_depth: float | None = Query(None, gt=0),
    sensor_depths: str | None = Query(None),
    vmc: str | None = Query(None),
    soil_type: str | None = Query(None),
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
):
    data=_get_etc_forecast(location, crop, sowing_date, start_date, method, root_depth, sensor_depths, vmc, rs_area, soil_type, latitude, longitude)
    content=create_etc_forecast_excel(data)
    safe="".join(c if c.isalnum() else "_" for c in data["crop"]).strip("_") or "crop"
    filename=f"ETc_Forecast_{safe}_{start_date.isoformat()}.xlsx"
    return StreamingResponse(BytesIO(content), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition":f'attachment; filename="{filename}"'})


@app.get("/health")
def health():
    return {"status": "ok", "service": "ETo Forecast Backend", "methods": ["Hargreaves-Samani", "FAO-56 Penman-Monteith"], "pressure_source": "elevation formula", "solar_radiation_source": "K_Rs × Ra × sqrt(Tmax − Tmin)", "version": app.version, "crop_coefficient_source": SOURCE_LABEL}


@app.get("/forecast", response_model=ForecastResponse)
def forecast(
    location: str | None = Query(None, min_length=2, max_length=100),
    start_date: date = Query(default_factory=date.today),
    method: str = Query("hargreaves-samani"),
    rs_area: str = Query("interior"),
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
):
    return _get_forecast(location, start_date, method, rs_area, latitude, longitude)


@app.get("/eto")
def single_day_eto(
    location: str | None = Query(None, min_length=2, max_length=100),
    selected_date: date = Query(default_factory=date.today, alias="date"),
    method: str = Query("hargreaves-samani"),
    rs_area: str = Query("interior"),
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
):
    data = _get_forecast(location, selected_date, method, rs_area, latitude, longitude)
    return {k: data[k] for k in ["location_input", "resolved_location", "country", "timezone", "latitude", "longitude", "elevation_m", "rs_area", "k_rs", "method", "weather_source"]} | data["forecast"][0]


@app.get("/forecast/excel")
def forecast_excel(
    location: str | None = Query(None, min_length=2, max_length=100),
    start_date: date = Query(default_factory=date.today),
    method: str = Query("hargreaves-samani"),
    rs_area: str = Query("interior"),
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
):
    data = _get_forecast(location, start_date, method, rs_area, latitude, longitude)
    try:
        content = create_forecast_excel(data)
    except Exception as exc:
        raise HTTPException(500, f"Could not create Excel file: {exc}")
    safe = "".join(c if c.isalnum() else "_" for c in data["resolved_location"]).strip("_") or "location"
    filename = f"ETo_Forecast_{safe}_{start_date.isoformat()}.xlsx"
    return StreamingResponse(BytesIO(content), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f'attachment; filename="{filename}"'})
