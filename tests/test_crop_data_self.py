
from datetime import date
from eto.crop_coefficients import list_crops, find_crop, kc_for_date, SOURCE_LABEL

def test_all_rd_df_kc_crops_loaded():
    crops=list_crops()
    assert len(crops)==126
    assert crops[0]["name"]=="Broccoli"
    assert any(c["name"]=="Cabbage" for c in crops)

def test_kc_values_from_sheet():
    c=find_crop("Cabbage")
    assert c.kc_ini==0.7 and c.kc_mid==1.05 and c.kc_end==0.95
    assert c.lini==40 and c.ldev==60 and c.lmid==50 and c.lend==15

def test_daily_kc_uses_sheet_stage_lengths():
    x=kc_for_date("Cabbage",date(2026,1,1),date(2026,1,1))
    assert x["crop_day"]==0
    assert x["kc"]==0.7
    assert x["source"]==SOURCE_LABEL

def test_missing_stage_lengths_are_not_invented():
    try:
        kc_for_date("Garlic",date(2026,1,1),date(2026,1,1))
    except ValueError as e:
        assert "stage length" in str(e).lower()
    else:
        raise AssertionError("Expected missing stage lengths to be rejected")
