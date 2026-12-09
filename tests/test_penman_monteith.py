from eto.penman_monteith import calculate_eto, atmospheric_pressure_from_elevation, solar_radiation_from_temperature

def test_penman_monteith_nonnegative():
    r = calculate_eto(30.97, 227, 34, 26, 65, 3.0, 0.16, 250)
    assert r["eto"] >= 0

def test_penman_monteith_uses_u2_directly():
    r = calculate_eto(30.97, 227, 34, 26, 65, 3.0, 0.16, 250)
    assert r["u2"] == 3.0

def test_invalid_rh():
    try:
        calculate_eto(30.97, 227, 34, 26, 120, 3, 0.16, 250)
        assert False
    except ValueError:
        assert True


def test_pressure_from_elevation_formula():
    p = atmospheric_pressure_from_elevation(0)
    assert abs(p - 101.3) < 1e-9
    p2 = atmospheric_pressure_from_elevation(1000)
    assert p2 < p


def test_temperature_based_solar_radiation():
    r = solar_radiation_from_temperature(30.97, 227, 34, 26, 0.16)
    assert r["rs"] >= 0
    assert r["ra"] > 0
    assert r["k_rs"] == 0.16


def test_coastal_krs_is_higher():
    a = solar_radiation_from_temperature(30.97, 227, 34, 26, 0.16)
    b = solar_radiation_from_temperature(30.97, 227, 34, 26, 0.19)
    assert b["rs"] > a["rs"]
