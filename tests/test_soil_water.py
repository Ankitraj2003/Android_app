from eto.soil_water import list_soils, storage_limits, calculate_bounded_water_balance

def test_soil_catalog():
    soils=list_soils()
    assert len(soils)==9
    assert any(x["soil_type"]=="Clay" for x in soils)

def test_storage_limits():
    x=storage_limits("Loam", 0.6)
    assert round(x["sfc_mm"],3)==150.0
    assert round(x["spwp_mm"],3)==72.0
    assert round(x["taw_mm"],3)==78.0

def test_storage_cannot_exceed_smax():
    rows=[{"rainfall_mm":50,"etc_mm_day":5,"daily_root_depth_m":0.6}]
    out=calculate_bounded_water_balance(145, rows, "Loam")
    assert out[0]["storage_final_mm"]==150.0
    assert out[0]["excess_water_mm"]==40.0

def test_storage_below_smin_is_not_artificially_filled():
    rows=[{"rainfall_mm":0,"etc_mm_day":20,"daily_root_depth_m":0.6}]
    out=calculate_bounded_water_balance(75, rows, "Loam")
    assert out[0]["storage_final_mm"]==55.0
    assert out[0]["soil_water_deficit_mm"]==87.2

def test_effective_rainfall_never_exceeds_rainfall():
    rows=[{"rainfall_mm":0.7,"etc_mm_day":4.658,"daily_root_depth_m":0.6}]
    out=calculate_bounded_water_balance(267.812, rows, "Loam")
    assert out[0]["effective_rainfall_mm"] == 0.7
    assert out[0]["effective_rainfall_mm"] <= out[0]["rainfall_mm"]
    assert out[0]["excess_water_mm"] >= 0.0

def test_capacity_adjustment_is_not_subtracted_from_rainfall():
    rows=[{"rainfall_mm":0.7,"etc_mm_day":4.658,"daily_root_depth_m":0.1}]
    out=calculate_bounded_water_balance(267.812, rows, "Loam")
    assert out[0]["effective_rainfall_mm"] == 0.7
    assert out[0]["capacity_adjustment_mm"] > 0.0

def test_user_example_delta_storage_is_rainfall_minus_etc():
    rows=[{"rainfall_mm":10.9,"etc_mm_day":3.621,"daily_root_depth_m":0.35}]
    out=calculate_bounded_water_balance(57.5, rows, "Silt clay loam")
    assert round(out[0]["effective_rainfall_mm"], 3) == 10.9
    assert round(out[0]["delta_storage_mm"], 3) == 7.279
    assert round(out[0]["storage_raw_mm"], 3) == 64.779
    assert round(out[0]["storage_final_mm"], 3) == 64.779

def test_storage_above_smax_becomes_excess_and_is_capped():
    rows=[{"rainfall_mm":50,"etc_mm_day":5,"daily_root_depth_m":0.6}]
    out=calculate_bounded_water_balance(145, rows, "Loam")
    assert out[0]["storage_raw_mm"] == 190.0
    assert out[0]["storage_final_mm"] == 150.0
    assert out[0]["excess_water_mm"] == 40.0


def test_initial_storage_midpoint_calculation():
    from eto.soil_water import calculate_storage
    storage, layers = calculate_storage(
        60, [10, 20, 30], [20, 10, 5]
    )
    assert round(storage, 3) == 57.5
    assert [round(x, 3) for x in layers] == [15.0, 10.0, 35.0]


def test_deficit_uses_crop_depletion_fraction_threshold():
    from eto.soil_water import calculate_bounded_water_balance
    rows = [{"rainfall_mm": 0, "etc_mm_day": 0, "daily_root_depth_m": 0.6}]
    out = calculate_bounded_water_balance(100, rows, "Loam", depletion_fraction=0.5)[0]
    assert out["sfc_mm"] == 150.0
    assert out["spwp_mm"] == 72.0
    assert out["depletion_fraction_table22"] == 0.5
    assert out["depletion_fraction"] == 0.7
    assert out["smin_mm"] == 95.4
    assert out["soil_water_deficit_mm"] == 0.0


def test_sensor_filter_for_current_crop_root():
    sensor_depths = [10.0, 20.0, 30.0, 40.0]
    vmc = [20.0, 15.0, 10.0, 5.0]
    current_root_cm = 30.0
    used = [(d, v) for d, v in zip(sensor_depths, vmc) if d <= current_root_cm]
    assert used == [(10.0, 20.0), (20.0, 15.0), (30.0, 10.0)]


def test_depletion_fraction_adjusts_with_daily_etc_and_is_limited():
    rows = [
        {"rainfall_mm": 0, "etc_mm_day": 10, "daily_root_depth_m": 0.6},
        {"rainfall_mm": 0, "etc_mm_day": 0, "daily_root_depth_m": 0.6},
    ]
    out = calculate_bounded_water_balance(150, rows, "Loam", depletion_fraction=0.5)
    assert out[0]["depletion_fraction_table22"] == 0.5
    assert out[0]["depletion_fraction"] == 0.3
    assert out[1]["depletion_fraction"] == 0.7


def test_depletion_fraction_adjustment_is_clamped_to_fao_limits():
    rows = [
        {"rainfall_mm": 0, "etc_mm_day": 30, "daily_root_depth_m": 0.6},
        {"rainfall_mm": 0, "etc_mm_day": -10, "daily_root_depth_m": 0.6},
    ]
    out = calculate_bounded_water_balance(150, rows, "Loam", depletion_fraction=0.5)
    assert out[0]["depletion_fraction"] == 0.1
    assert out[1]["depletion_fraction"] == 0.7
