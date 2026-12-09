from io import BytesIO
from openpyxl import Workbook
from openpyxl.styles import Font, Alignment, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.chart import LineChart, BarChart, Reference
from openpyxl.chart.label import DataLabelList

TITLE = PatternFill("solid", fgColor="1F4E78")
HEADER = PatternFill("solid", fgColor="D9EAF7")
SUB = PatternFill("solid", fgColor="EAF2F8")

def _style_sheet(ws):
    ws.freeze_panes = "A2"
    for cells in ws.columns:
        letter = get_column_letter(cells[0].column)
        width = max([len(str(c.value)) for c in cells if c.value is not None] + [12])
        ws.column_dimensions[letter].width = min(width + 2, 45)

def _summary_sheet(wb, title, data, summary, is_etc=False):
    ws = wb.create_sheet("Summary")
    ws["A1"] = title
    ws["A1"].font = Font(bold=True, size=18, color="FFFFFF")
    ws["A1"].fill = TITLE
    ws.merge_cells("A1:F1")
    meta = [
        ("Location", data["resolved_location"]),
        ("Country", data.get("country") or ""),
        ("Latitude", data["latitude"]),
        ("Longitude", data["longitude"]),
        ("Elevation (m)", data.get("elevation_m")), 
        ("K_Rs", data.get("k_rs")), 
        ("Rs Area", data.get("rs_area")), 
        ("Timezone", data.get("timezone") or ""),
        ("Selected ETo Method", data["method"]),
    ]
    if is_etc:
        meta += [("Crop", data["crop"]), ("Sowing Date", data["sowing_date"]), ("Forecast Start", data["forecast_start_date"])]
        if data.get("storage"):
            st = data["storage"]
            meta += [("Root-zone Depth (cm)", st.get("root_depth_cm")),
                     ("S0 Root Depth Used (cm)", st.get("initial_storage_root_depth_cm", st.get("root_depth_cm"))),
                     ("Initial Storage S0 (mm)", st.get("initial_storage_mm")),
                     ("Final Storage S7 (mm)", st.get("selected_final_storage_mm")),
                     ("Total Delta S (mm)", st.get("selected_total_delta_storage_mm")),
                     ("Soil Type", st.get("soil_type")), ("FC", st.get("fc")), ("PWP", st.get("pwp")),
                     ("DF Table 22 (ETc ≈ 5 mm/day)", st.get("depletion_fraction_table22", st.get("depletion_fraction"))),
                     ("DF Adjustment", "DF_adjusted = clamp(DF_Table22 + 0.04 × (5 − ETc), 0.1, 0.8)"),
                     ("Total Excess/Runoff-Drainage (mm)", st.get("selected_total_excess_mm")),
                     ("Total Soil Water Deficit (mm)", st.get("selected_total_deficit_mm")),
                     ("Total Capacity Adjustment (mm)", st.get("selected_total_capacity_adjustment_mm"))]
    r = 3
    for k, v in meta:
        ws.cell(r, 1, k).font = Font(bold=True)
        ws.cell(r, 2, v)
        r += 1
    r += 1
    ws.cell(r, 1, "Metric").font = Font(bold=True)
    ws.cell(r, 2, "Selected").font = Font(bold=True)
    ws.cell(r, 3, "Hargreaves-Samani").font = Font(bold=True)
    ws.cell(r, 4, "FAO-56 Penman-Monteith").font = Font(bold=True)
    for c in range(1, 5): ws.cell(r, c).fill = HEADER
    metric_labels = [
        ("Average (mm/day)", "average"),
        ("Maximum (mm/day)", "maximum"),
        ("Maximum day", "maximum_date"),
        ("Minimum (mm/day)", "minimum"),
        ("Minimum day", "minimum_date"),
        ("Total 7-day (mm)", "total"),
    ]
    for i, (label, key) in enumerate(metric_labels, r + 1):
        ws.cell(i, 1, label)
        ws.cell(i, 2, summary["selected"].get(key))
        ws.cell(i, 3, summary["hargreaves_samani"].get(key))
        ws.cell(i, 4, summary["penman_monteith"].get(key))
    _style_sheet(ws)
    return ws

def _add_line_chart(ws, title, y_title, min_col, max_col, anchor, rows_count):
    chart = LineChart()
    chart.title = title
    chart.y_axis.title = y_title
    chart.x_axis.title = "Date"
    chart.height = 8
    chart.width = 15
    data = Reference(ws, min_col=min_col, max_col=max_col, min_row=1, max_row=rows_count)
    cats = Reference(ws, min_col=1, min_row=2, max_row=rows_count)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.legend.position = "b"
    ws.add_chart(chart, anchor)


def _add_bar_chart(ws, title, y_title, min_col, max_col, anchor, rows_count):
    chart = BarChart()
    chart.type = "col"
    chart.style = 10
    chart.title = title
    chart.y_axis.title = y_title
    chart.x_axis.title = "Date"
    chart.height = 8
    chart.width = 15
    data = Reference(ws, min_col=min_col, max_col=max_col, min_row=1, max_row=rows_count)
    cats = Reference(ws, min_col=1, min_row=2, max_row=rows_count)
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(cats)
    chart.legend.position = "b"
    ws.add_chart(chart, anchor)

def create_forecast_excel(data: dict) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "ETo Forecast"
    ws["A1"] = "7-Day ETo Forecast — Hargreaves-Samani + FAO-56 Penman-Monteith"
    ws["A1"].font = Font(bold=True, size=16, color="FFFFFF"); ws["A1"].fill = TITLE; ws.merge_cells("A1:Q1")
    metadata = [("Location", data["resolved_location"]), ("Country", data.get("country") or ""),
                ("Latitude", data["latitude"]), ("Longitude", data["longitude"]),
                ("Timezone", data.get("timezone") or ""), ("Selected Method", data["method"]),
                ("Weather Source", data["weather_source"])]
    row = 3
    for label, value in metadata:
        ws.cell(row, 1, label).font = Font(bold=True); ws.cell(row, 2, value); row += 1
    table_row = row + 1
    headers = ["Date", "DOY", "Tmax °C", "Tmin °C", "Tmean °C", "RHmean %", "ea (kPa)", "Wind 2m m/s",
               "Rs (calculated) MJ/m²/day", "Pressure (calculated) kPa", "Ra MJ/m²/day", "HS ETo mm/day", "FAO-56 PM ETo mm/day",
               "Selected ETo mm/day", "Rainfall mm", "Rainfall cm", "Rn MJ/m²/day", "VPD kPa"]
    for c, h in enumerate(headers, 1):
        cell = ws.cell(table_row, c, h); cell.font = Font(bold=True); cell.fill = HEADER; cell.alignment = Alignment(horizontal="center")
    for r, item in enumerate(data["forecast"], table_row + 1):
        vals = [item["date"], item["day_of_year"], item["tmax_c"], item["tmin_c"], item["tmean_c"], item["rh_mean_pct"], item["pm_actual_vapor_pressure_kpa"], item["wind_speed_2m_m_s"], item["solar_radiation_mj_m2_day"], item["pressure_kpa"], item["ra_mj_m2_day"], item["hargreaves_samani_eto_mm_day"], item["penman_monteith_eto_mm_day"], item["eto_mm_day"], item["rainfall_mm"], item["rainfall_cm"], item["pm_net_radiation_mj_m2_day"], item["pm_vapor_pressure_deficit_kpa"]]
        for c, value in enumerate(vals, 1): ws.cell(r, c, value)
    # Chart-ready compact sheet
    ch = wb.create_sheet("ETo Charts")
    chart_headers = ["Date", "HS ETo", "FAO-56 PM ETo", "Selected ETo", "Tmax", "Tmin", "Rainfall"]
    for c,h in enumerate(chart_headers,1): ch.cell(1,c,h).font=Font(bold=True); ch.cell(1,c).fill=HEADER
    for r,item in enumerate(data["forecast"],2):
        for c,v in enumerate([item["date"],item["hargreaves_samani_eto_mm_day"],item["penman_monteith_eto_mm_day"],item["eto_mm_day"],item["tmax_c"],item["tmin_c"],item["rainfall_mm"]],1): ch.cell(r,c,v)
    _add_line_chart(ch,"ETo Comparison","ETo (mm/day)",2,4,"H2",1+len(data["forecast"]))
    _add_line_chart(ch,"Tmax and Tmin","Temperature (°C)",5,6,"H20",1+len(data["forecast"]))
    _add_bar_chart(ch,"Rainfall Forecast","Rainfall (mm)",7,7,"H38",1+len(data["forecast"]))
    _summary_sheet(wb,"7-Day ETo Forecast Summary",data,data["summary"],False)
    method = wb.create_sheet("Methods")
    method["A1"]="ETo Methods Used"; method["A1"].font=Font(bold=True,size=14)
    method["A3"]="Hargreaves-Samani"; method["A3"].font=Font(bold=True); method["A4"]="ETo = 0.0023 × Ra × (Tmean + 17.8) × √(Tmax − Tmin)"
    method["A6"]="FAO-56 Penman-Monteith"; method["A6"].font=Font(bold=True); method["A7"]="ETo = [0.408Δ(Rn−G) + γ(900/(T+273))u₂(es−ea)] / [Δ + γ(1+0.34u₂)]"
    method["A9"]="Atmospheric pressure"; method["B9"]="P = 101.3 × ((293 − 0.0065Z) / 293)^5.26, where Z is location elevation (m)."
    method["A11"]="Solar radiation"; method["B11"]="Rs = K_Rs × Ra × √(Tmax − Tmin). K_Rs = 0.16 for interior areas and 0.19 for coastal areas."
    method["A12"]="Actual vapor pressure"; method["B12"]="RHmean is obtained directly from the weather API; ea = (RHmean / 100) × es, where es is mean saturation vapor pressure."
    method["A13"]="Comparison"; method["B13"]="Both ETo equations are calculated for every day. Selected ETo is the method chosen by the user."
    for sh in wb.worksheets: _style_sheet(sh)
    output=BytesIO(); wb.save(output); return output.getvalue()

def create_etc_forecast_excel(data: dict) -> bytes:
    wb=Workbook(); ws=wb.active; ws.title="ETc Forecast"
    ws["A1"]="7-Day Crop Evapotranspiration Forecast (ETc) — Hargreaves-Samani + FAO-56 PM"; ws["A1"].font=Font(bold=True,size=16,color="FFFFFF"); ws["A1"].fill=TITLE; ws.merge_cells("A1:V1")
    meta=[("Location",data["resolved_location"]),("Country",data.get("country") or ""),("Latitude",data["latitude"]),("Longitude",data["longitude"]),("Timezone",data.get("timezone") or ""),("Crop",data["crop"]),("Sowing Date",data["sowing_date"]),("Forecast Start",data["forecast_start_date"]),("ETo Method",data["method"]),("Elevation (m)",data.get("elevation_m")),("Avg Max Root Depth (m)",data.get("crop_profile",{}).get("root_depth_m")),("Root Depth Basis",data.get("crop_profile",{}).get("root_depth_basis")),("K_Rs",data.get("k_rs")),("Rs Area",data.get("rs_area")),("Kc Source",data["kc_source"]),("Kc Source URL",data.get("kc_source_url", ""))]
    rr=3
    for k,v in meta: ws.cell(rr,1,k).font=Font(bold=True); ws.cell(rr,2,v); rr+=1
    r0=rr+1
    headers=["Date","Crop Day","Growth Stage","Root Depth (m)","Kc","HS ETo mm/day","FAO-56 PM ETo mm/day","Selected ETo mm/day","HS ETc mm/day","FAO-56 PM ETc mm/day","Selected ETc mm/day","Tmax °C","Tmin °C","Tmean °C","RHmean %","ea (kPa)","Wind 2m m/s","Rs (calculated) MJ/m²/day","Pressure (calculated) kPa","Ra MJ/m²/day","Rainfall mm","Rainfall cm","Effective P mm","ETc mm/day","S0 Storage mm","Delta S mm","Raw Storage mm","Spwp (PWP) mm","Sfc (FC) mm","DF Table 22","DF Adjusted","S Threshold mm","S1 Storage mm","Gravity Drainage mm","Irrigation Required in mm","Capacity Adjustment mm","HS Storage mm","PM Storage mm","Latitude","Longitude"]
    for c,h in enumerate(headers,1): x=ws.cell(r0,c,h); x.font=Font(bold=True); x.fill=HEADER; x.alignment=Alignment(horizontal="center")
    for r,item in enumerate(data["forecast"],r0+1):
        vals=[item["date"],item["crop_day"],item["growth_stage"],item.get("daily_root_depth_m"),item["kc"],item["hargreaves_samani_eto_mm_day"],item["penman_monteith_eto_mm_day"],item["eto_mm_day"],item["etc_hs_mm_day"],item["etc_pm_mm_day"],item["etc_mm_day"],item["tmax_c"],item["tmin_c"],item["tmean_c"],item["rh_mean_pct"],item["pm_actual_vapor_pressure_kpa"],item["wind_speed_2m_m_s"],item["solar_radiation_mj_m2_day"],item["pressure_kpa"],item["ra_mj_m2_day"],item["rainfall_mm"],item["rainfall_cm"],item.get("effective_rainfall_mm"),item.get("etc_mm_day"),item.get("storage_initial_mm"),item.get("delta_storage_mm"),item.get("storage_raw_mm"),item.get("spwp_mm"),item.get("sfc_mm"),item.get("depletion_fraction_table22", item.get("depletion_fraction")),item.get("depletion_fraction_adjusted", item.get("depletion_fraction")),item.get("smin_mm"),item.get("storage_final_mm"),item.get("excess_water_mm"),item.get("soil_water_deficit_mm"),item.get("capacity_adjustment_mm"),item.get("storage_final_hs_mm"),item.get("storage_final_pm_mm"),data["latitude"],data["longitude"]]
        for c,v in enumerate(vals,1): ws.cell(r,c,v)
    ch=wb.create_sheet("ETc Charts")
    hdr=["Date","HS ETc","FAO-56 PM ETc","Selected ETc","Kc","Root Depth","Rainfall","Selected Storage","Sfc","Spwp","S Threshold","HS Storage","PM Storage","DF Table 22","DF Adjusted","Delta S","Excess Water"]
    for c,h in enumerate(hdr,1): ch.cell(1,c,h).font=Font(bold=True); ch.cell(1,c).fill=HEADER
    for r,item in enumerate(data["forecast"],2):
        for c,v in enumerate([item["date"],item["etc_hs_mm_day"],item["etc_pm_mm_day"],item["etc_mm_day"],item["kc"],item.get("daily_root_depth_m"),item["rainfall_mm"],item.get("storage_final_mm"),item.get("sfc_mm"),item.get("spwp_mm"),item.get("smin_mm"),item.get("storage_final_hs_mm"),item.get("storage_final_pm_mm"),item.get("depletion_fraction_table22", item.get("depletion_fraction")),item.get("depletion_fraction_adjusted", item.get("depletion_fraction")),item.get("delta_storage_mm"),item.get("excess_water_mm")],1): ch.cell(r,c,v)
    _add_line_chart(ch,"ETc Comparison","ETc (mm/day)",2,4,"G2",1+len(data["forecast"]))
    _add_line_chart(ch,"Daily Kc","Kc",5,5,"G20",1+len(data["forecast"]))
    _add_line_chart(ch,"Crop Root Depth","Root Depth (m)",6,6,"G38",1+len(data["forecast"]))
    _add_bar_chart(ch,"Rainfall Forecast","Rainfall (mm)",7,7,"L55",1+len(data["forecast"]))
    if data.get("storage",{}):
        _add_line_chart(ch,"Soil Water Storage","Storage (mm)",8,13,"L2",1+len(data["forecast"]))
        _add_line_chart(ch,"Daily Delta Storage","Delta S (mm)",13,13,"L20",1+len(data["forecast"]))
        _add_line_chart(ch,"Depletion Fraction","DF",14,15,"L55",1+len(data["forecast"]))
        _add_bar_chart(ch,"Excess Water / Runoff-Drainage","Water (mm)",14,14,"L38",1+len(data["forecast"]))
    _summary_sheet(wb,"7-Day ETc Forecast Summary",data,data["summary"],True)
    note=wb.create_sheet("Kc Reference")
    note["A1"]="Crop Kc Reference"; note["A1"].font=Font(bold=True,size=14)
    note["A3"]="Formula"; note["B3"]="ETc = Kc × ETo"
    note["A4"]="Comparison formulas"; note["B4"]="ETc(HS) = Kc × ETo(HS); ETc(PM) = Kc × ETo(PM)"
    note["A5"]="Root depth"; note["B5"]="Sowing day is Crop Day 0; no root growth occurs from Day 0 to Day 1. Root depth then increases linearly using (Crop Day - 1)/(Lini + Ldev - 1) until Avg Max Root Depth, then remains constant."
    note["A6"]="Kc source"; note["B6"]=data["kc_source"]
    note["A7"]="Source URL"; note["B7"]=data.get("kc_source_url","")
    note["A8"]="Soil-water threshold"; note["B8"]="Sfc = storage at Field Capacity; Spwp = storage at Permanent Wilting Point; DF_Table22 is the crop value from RD_Df_Kc for ETc ≈ 5 mm/day; DF_adjusted = clamp(DF_Table22 + 0.04 × (5 − ETc), 0.1, 0.8); Smin = Sfc − [(Sfc − Spwp) × DF_adjusted]."
    note["A9"]="Important"; note["B9"]="Kc values and crop/stage data are loaded directly from Crop_Data_Self.xlsx, sheet RD_Df_Kc. No online FAO crop catalog is used by this version."
    if data.get("storage"):
        sw = wb.create_sheet("Soil Water Balance")
        sw["A1"] = "Soil Water Balance"; sw["A1"].font=Font(bold=True,size=14)
        sw["A3"] = "Equation"; sw["B3"] = "Delta S = P - ETc; S1 = S0 + Delta S"
        sw["A4"] = "Initial Storage S0 (mm)"; sw["B4"] = data["storage"].get("initial_storage_mm")
        sw["A5"] = "Soil Domain Depth"; sw["B5"] = data["storage"].get("root_depth_cm")
        sw["A6"] = "Storage rule"; sw["B6"] = "S1 = min(Sfc, Sraw); Smin is the crop depletion/stress threshold. If Sraw < Smin, storage is not artificially raised; the deficit is reported."
        sw["A7"] = "Date"; sw["B7"] = "Rainfall P (mm)"; sw["C7"] = "Selected ETc (mm)"; sw["D7"] = "Delta S (mm)"; sw["E7"] = "S0 (mm)"; sw["F7"] = "S1 (mm)"; sw["G7"] = "HS S1 (mm)"; sw["H7"] = "PM S1 (mm)"
        for c in range(1,9): sw.cell(7,c).font=Font(bold=True); sw.cell(7,c).fill=HEADER
        for rr,item in enumerate(data["forecast"],8):
            vals=[item["date"],item["rainfall_mm"],item["etc_mm_day"],item.get("delta_storage_mm"),item.get("storage_initial_mm"),item.get("storage_final_mm"),item.get("storage_final_hs_mm"),item.get("storage_final_pm_mm")]
            for c,v in enumerate(vals,1): sw.cell(rr,c,v)
        _style_sheet(sw)
    for sh in wb.worksheets: _style_sheet(sh)
    out=BytesIO(); wb.save(out); return out.getvalue()
