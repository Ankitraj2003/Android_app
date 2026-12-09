from datetime import date
from eto.dashboard_utils import add_summaries, add_etc_summaries


def rows():
    return [
        {"date": date(2026,8,1), "eto_mm_day": 4.0, "hargreaves_samani_eto_mm_day": 3.5, "penman_monteith_eto_mm_day": 4.5, "etc_mm_day": 2.0, "etc_hs_mm_day": 1.75, "etc_pm_mm_day": 2.25},
        {"date": date(2026,8,2), "eto_mm_day": 6.0, "hargreaves_samani_eto_mm_day": 5.5, "penman_monteith_eto_mm_day": 6.5, "etc_mm_day": 3.0, "etc_hs_mm_day": 2.75, "etc_pm_mm_day": 3.25},
        {"date": date(2026,8,3), "eto_mm_day": 5.0, "hargreaves_samani_eto_mm_day": 4.5, "penman_monteith_eto_mm_day": 5.5, "etc_mm_day": 2.5, "etc_hs_mm_day": 2.25, "etc_pm_mm_day": 2.75},
    ]


def test_eto_summary():
    s = add_summaries(rows())["selected"]
    assert s["average"] == 5.0
    assert s["maximum"] == 6.0
    assert s["minimum"] == 4.0
    assert s["total"] == 15.0
    assert s["maximum_date"] == "2026-08-02"


def test_etc_summary_and_comparison():
    s = add_etc_summaries(rows())
    assert s["selected"]["total"] == 7.5
    assert s["hargreaves_samani"]["average"] == 2.25
    assert s["penman_monteith"]["maximum"] == 3.25
