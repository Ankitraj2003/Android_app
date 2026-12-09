from datetime import date
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class DailyETo(BaseModel):
    date: date
    day_of_year: int
    tmax_c: float
    tmin_c: float
    tmean_c: float
    rh_mean_pct: float
    wind_speed_2m_m_s: float
    solar_radiation_mj_m2_day: float
    pressure_kpa: float
    ra_mj_m2_day: float
    hargreaves_samani_eto_mm_day: float
    penman_monteith_eto_mm_day: float
    eto_mm_day: float
    selected_method: str
    pm_net_radiation_mj_m2_day: float
    pm_vapor_pressure_deficit_kpa: float
    pm_actual_vapor_pressure_kpa: float
    pm_wind_speed_2m_m_s: float
    rainfall_mm: float
    rainfall_cm: float

class ForecastResponse(BaseModel):
    location_input: str
    resolved_location: str
    country: Optional[str] = None
    timezone: Optional[str] = None
    latitude: float
    longitude: float
    elevation_m: float
    rs_area: str
    k_rs: float
    method: str
    weather_source: str
    forecast_days: int
    forecast: List[DailyETo]
    summary: Dict[str, Any]

class DailyETc(DailyETo):
    crop: str
    sowing_date: date
    crop_day: int
    growth_stage: str
    kc: Optional[float] = None
    daily_root_depth_m: Optional[float] = None
    root_depth_basis: Optional[str] = None
    root_depth_development_end_day: Optional[float] = None
    etc_mm_day: Optional[float] = None
    etc_hs_mm_day: Optional[float] = None
    etc_pm_mm_day: Optional[float] = None
    kc_source: str
    storage_initial_mm: Optional[float] = None
    delta_storage_mm: Optional[float] = None
    storage_final_mm: Optional[float] = None
    storage_final_hs_mm: Optional[float] = None
    storage_final_pm_mm: Optional[float] = None
    delta_storage_hs_mm: Optional[float] = None
    delta_storage_pm_mm: Optional[float] = None
    effective_rainfall_mm: Optional[float] = None
    excess_water_mm: Optional[float] = None
    runoff_drainage_mm: Optional[float] = None
    soil_water_deficit_mm: Optional[float] = None
    storage_raw_mm: Optional[float] = None
    sfc_mm: Optional[float] = None
    spwp_mm: Optional[float] = None
    smin_mm: Optional[float] = None
    depletion_fraction: Optional[float] = None
    depletion_fraction_adjusted: Optional[float] = None
    depletion_fraction_table22: Optional[float] = None
    depletion_fraction_adjustment_formula: Optional[str] = None
    taw_mm: Optional[float] = None

class ETcForecastResponse(BaseModel):
    location_input: str
    resolved_location: str
    country: Optional[str] = None
    timezone: Optional[str] = None
    latitude: float
    longitude: float
    elevation_m: float
    rs_area: str
    k_rs: float
    method: str
    crop: str
    sowing_date: date
    forecast_start_date: date
    kc_source: str
    kc_source_url: Optional[str] = None
    forecast_days: int
    forecast: List[DailyETc]
    summary: Dict[str, Any]
    crop_profile: Dict[str, Any]
    storage: Optional[Dict[str, Any]] = None
    soil: Optional[Dict[str, Any]] = None
