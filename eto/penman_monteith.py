import math


def atmospheric_pressure_from_elevation(elevation_m: float) -> float:
    """Atmospheric pressure (kPa) from elevation using the supplied formula."""
    if not math.isfinite(float(elevation_m)):
        raise ValueError("Elevation must be a finite number.")
    if elevation_m < 0:
        raise ValueError("Elevation cannot be negative for this implementation.")
    return 101.3 * (((293.0 - 0.0065 * elevation_m) / 293.0) ** 5.26)


def solar_radiation_from_temperature(
    latitude: float,
    day_of_year: int,
    tmax: float,
    tmin: float,
    k_rs: float = 0.16,
) -> dict:
    """Estimate daily Rs from the supplied Hargreaves-type temperature formula."""
    if k_rs not in (0.16, 0.19):
        raise ValueError("K_Rs must be 0.16 for interior or 0.19 for coastal areas.")
    if tmax < tmin:
        raise ValueError("Tmax cannot be lower than Tmin.")
    from eto.hargreaves import extraterrestrial_radiation
    ra = extraterrestrial_radiation(latitude, day_of_year)
    rs = k_rs * ra * math.sqrt(max(0.0, tmax - tmin))
    return {"ra": ra, "rs": rs, "k_rs": k_rs}



def _svp(t_c: float) -> float:
    return 0.6108 * math.exp((17.27 * t_c) / (t_c + 237.3))


def saturation_vapor_pressure(tmax: float, tmin: float) -> float:
    return (_svp(tmax) + _svp(tmin)) / 2.0


def actual_vapor_pressure(tmax: float, tmin: float, rh_mean: float) -> float:
    """Actual vapor pressure from RHmean supplied directly by the weather API.

    ea = (RHmean / 100) * es
    """
    if not 0 <= rh_mean <= 100:
        raise ValueError("Mean relative humidity must be between 0 and 100%.")
    es = saturation_vapor_pressure(tmax, tmin)
    return (rh_mean / 100.0) * es


def slope_vapor_pressure_curve(tmean: float) -> float:
    return 4098.0 * _svp(tmean) / ((tmean + 237.3) ** 2)


def psychrometric_constant(pressure_kpa: float) -> float:
    if pressure_kpa <= 0:
        raise ValueError("Atmospheric pressure must be positive.")
    return 0.000665 * pressure_kpa


def net_radiation_from_solar(
    latitude: float,
    day_of_year: int,
    solar_radiation_mj_m2_day: float,
    tmax: float,
    tmin: float,
    ea_kpa: float,
    elevation_m: float = 0.0,
) -> dict:
    """FAO-56 daily net radiation from the supplied temperature-based Rs estimate.

    Rs is in MJ m-2 day-1. Here Rs is supplied by the user-specified
    elevation. Rso is capped at 0.75 Ra + elevation correction as recommended
    by FAO-56 Eq. 37.
    """
    from eto.hargreaves import extraterrestrial_radiation

    if solar_radiation_mj_m2_day < 0:
        raise ValueError("Solar radiation cannot be negative.")
    ra = extraterrestrial_radiation(latitude, day_of_year)
    rso = (0.75 + 2e-5 * elevation_m) * ra
    rs = solar_radiation_mj_m2_day
    rns = (1 - 0.23) * rs

    sigma = 4.903e-9
    tmax_k = tmax + 273.16
    tmin_k = tmin + 273.16
    cloud_term = 1.35 * min(rs / rso, 1.0) - 0.35 if rso > 0 else 0.0
    rnl = sigma * ((tmax_k**4 + tmin_k**4) / 2) * (0.34 - 0.14 * math.sqrt(max(ea_kpa, 0.0))) * cloud_term
    rn = rns - rnl
    return {"ra": ra, "rso": rso, "rns": rns, "rnl": rnl, "rn": rn}


def calculate_eto(
    latitude: float,
    day_of_year: int,
    tmax: float,
    tmin: float,
    rh_mean: float,
    wind_speed_2m: float,
    k_rs: float = 0.16,
    elevation_m: float = 0.0,
) -> dict:
    """FAO-56 reference ETo, daily timestep, grass reference surface."""
    values = [tmax, tmin, rh_mean, wind_speed_2m, elevation_m, k_rs]
    if not all(math.isfinite(float(x)) for x in values):
        raise ValueError("All Penman-Monteith inputs must be finite numbers.")
    if tmax < tmin:
        raise ValueError("Tmax cannot be lower than Tmin.")
    if wind_speed_2m < 0:
        raise ValueError("Wind speed cannot be negative.")

    pressure_kpa = atmospheric_pressure_from_elevation(elevation_m)
    solar = solar_radiation_from_temperature(
        latitude, day_of_year, tmax, tmin, k_rs
    )
    solar_radiation_mj_m2_day = solar["rs"]

    tmean = (tmax + tmin) / 2.0
    # FAO-56 Penman–Monteith requires wind speed at 2 m.
    # The weather service supplies daily 10 m wind; services.weather converts it to u2 before this function is called.
    u2 = wind_speed_2m
    es = saturation_vapor_pressure(tmax, tmin)
    ea = actual_vapor_pressure(tmax, tmin, rh_mean)
    delta = slope_vapor_pressure_curve(tmean)
    gamma = psychrometric_constant(pressure_kpa)
    radiation = net_radiation_from_solar(
        latitude, day_of_year, solar_radiation_mj_m2_day,
        tmax, tmin, ea, elevation_m
    )
    rn = radiation["rn"]
    g = 0.0
    numerator = 0.408 * delta * (rn - g) + gamma * (900.0 / (tmean + 273.0)) * u2 * (es - ea)
    denominator = delta + gamma * (1.0 + 0.34 * u2)
    eto = numerator / denominator if denominator > 0 else 0.0

    return {
        "eto": max(0.0, eto), "tmean": tmean, "u2": u2,
        "es": es, "ea": ea, "delta": delta, "gamma": gamma,
        "rn": rn, "rns": radiation["rns"], "rnl": radiation["rnl"],
        "ra": radiation["ra"], "rso": radiation["rso"],
        "rs": solar_radiation_mj_m2_day, "k_rs": k_rs,
        "pressure_kpa": pressure_kpa, "elevation_m": elevation_m
    }
