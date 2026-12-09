from datetime import date, timedelta
from eto.crop_coefficients import find_crop, kc_for_date


def test_cabbage_lookup():
    c = find_crop("cabbage")
    assert c.kc_mid == 1.05
    assert c.root_depth_m == 0.65


def test_kc_initial_stage():
    d = date(2026, 1, 1)
    x = kc_for_date("cabbage", d, d)
    assert x["crop_day"] == 0
    assert x["kc"] == 0.7
    assert x["growth_stage"] == "initial"


def test_kc_outside_growing_period_is_constant_end_value():
    d = date(2026, 1, 1)
    x = kc_for_date("cabbage", d, d + timedelta(days=200))
    assert x["kc"] == 0.95
    assert x["growth_stage"] == "late-season-constant"


def test_root_depth_has_no_growth_from_day_0_to_day_1():
    d = date(2026, 1, 1)
    assert kc_for_date("cabbage", d, d)["daily_root_depth_m"] == 0.0
    assert kc_for_date("cabbage", d, d + timedelta(days=1))["daily_root_depth_m"] == 0.0


def test_root_depth_uses_day_minus_one_progress():
    d = date(2026, 1, 1)
    # Cabbage: Lini=40, Ldev=60, Avg Max Root Depth=0.65 m.
    # At crop day 40: progress is (40-1)/(100-1) = 39/99.
    x = kc_for_date("cabbage", d, d + timedelta(days=40))
    expected = 0.65 * 39 / 99
    assert abs(x["daily_root_depth_m"] - expected) < 1e-4
    assert x["root_depth_development_end_day"] == 100.0


def test_root_depth_reaches_max_at_end_of_development():
    d = date(2026, 1, 1)
    x = kc_for_date("cabbage", d, d + timedelta(days=100))
    assert abs(x["daily_root_depth_m"] - 0.65) < 1e-9


def test_root_depth_remains_constant_after_development():
    d = date(2026, 1, 1)
    x = kc_for_date("cabbage", d, d + timedelta(days=140))
    assert abs(x["daily_root_depth_m"] - 0.65) < 1e-9
