# Real-Time ETo Forecasting System v5

7-day real-time reference evapotranspiration forecasting with two selectable methods:

1. Hargreaves-Samani
2. FAO-56 Penman-Monteith

## Workflow

Location -> Geocoding -> Forecast weather -> Both ETo methods -> Selected method -> 7-day result -> Excel

Both methods are calculated for every forecast day so their values can be compared. The dropdown controls which method is designated as the primary/selected ETo forecast.

## FAO-56 Penman-Monteith inputs

The system retrieves Tmax, Tmin, RHmax, RHmin, wind speed at 10 m, shortwave radiation and surface pressure from Open-Meteo. Wind speed is converted from 10 m to 2 m according to FAO-56. Net radiation is calculated from forecast shortwave radiation and longwave radiation terms; daily soil heat flux G is taken as approximately zero.

The implementation follows the FAO-56 daily reference evapotranspiration formulation for the grass reference surface.

## Run

```powershell
pip install -r requirements.txt
uvicorn main:app --reload
```

Open `http://127.0.0.1:8000`.


## v6: Crop ET (ETc) forecasting

The system now extends ETo to crop evapotranspiration using the FAO-56 single crop coefficient approach:

`ETc = Kc × ETo`

Inputs:
- Location
- ETo method: Hargreaves-Samani or FAO-56 Penman-Monteith
- Crop
- Date of sowing
- ET forecast start date

The system calculates crop day from the sowing date, derives the daily Kc from the FAO segmented Kc curve, multiplies it by the selected ETo, and returns seven daily ETc values.

### Important scientific distinction
FAO-56 Kc values are not a live weather feed. They are reference crop coefficients. The live part is the meteorological forecast used for ETo. The daily Kc is generated from FAO-56 Kc_ini, Kc_mid and Kc_end plus crop growth-stage lengths. The included stage lengths are indicative defaults and should be replaced by locally observed/validated phenology when available.

Official FAO source: https://www.fao.org/4/x0490e/x0490e0b.htm

## Soil-water balance / storage (v6 dashboard addition)

The ETc dashboard can now calculate initial root-zone soil-water storage from user-entered root-zone depth, sensor depths and VMC values using the midpoint-layer method:

`Storage (mm) = 0.1 * sum[VMC(%) * layer thickness(cm)]`

For each forecast day the selected ETc and forecast rainfall are applied as:

`Delta S = P - ETc`

`S1 = S0 + Delta S`

The dashboard and Excel report also calculate the corresponding HS-based and FAO-56 PM-based storage trajectories for comparison. This is a simplified water balance: it assumes no runoff, drainage/deep percolation, irrigation, or other soil-water fluxes during the seven-day forecast. Negative storage is retained as a diagnostic signal rather than silently clipped.


## v6 pressure and solar-radiation update

For FAO-56 Penman-Monteith, atmospheric pressure is now calculated from the
location elevation returned by geocoding:

P = 101.3 × ((293 − 0.0065 Z) / 293)^5.26

where P is kPa and Z is elevation in metres.

Solar radiation is no longer taken from the weather forecast API. It is now
estimated from the supplied temperature-based relationship:

Rs = K_Rs × Ra × √(Tmax − Tmin)

The dashboard lets the user select:
- Interior area: K_Rs = 0.16
- Coastal area: K_Rs = 0.19

The selected K_Rs is used for every forecast day. Ra remains calculated from
latitude and day of year.

The weather API therefore supplies forecast Tmax, Tmin, relative humidity,
wind speed and precipitation, while pressure and Rs are calculated locally
from the selected formulas.


### Pressure and solar-radiation inputs shown in the dashboard

The location geocoder supplies latitude, longitude, timezone and elevation.
The dashboard displays elevation and the calculated pressure. The weather API
does not provide the pressure or Rs used by Penman-Monteith in this version.

For each forecast day:

P = 101.3 × ((293 − 0.0065 Z) / 293)^5.26

Rs = K_Rs × Ra × √(Tmax − Tmin)

The dashboard explicitly selects Interior (K_Rs = 0.16) or Coastal
(K_Rs = 0.19). This choice is passed through the ETo and ETc APIs and is
included in Excel reports.

\n## Crop Kc source — user spreadsheet\n\nThis version loads the crop catalog directly from `data/Crop_Data_Self.xlsx`, sheet `RD_Df_Kc`. The dashboard dropdown contains every crop name in that sheet. Kc_ini, Kc_mid, Kc_end and stage-length fields are read directly from the spreadsheet. If stage lengths are missing or non-numeric for a selected crop, the API does not invent them; it returns a clear validation error because a daily Kc curve cannot be derived from the supplied data alone.\n

## Latest crop ET updates

- If crop day exceeds the RD_Df_Kc total growth period, Kc is held constant at `Kc end` and the stage is reported as `late-season-constant`.
- `Avg Max Root Depth(m)` from `RD_Df_Kc` is treated as the maximum root depth reached at the end of `Lini + Ldev`. Sowing is Crop Day 0; there is no root-depth increase from Day 0 to Day 1. Root depth then uses `(Crop Day - 1) / (Lini + Ldev - 1)` until the maximum is reached, then remains constant.
- The dashboard and Excel report include daily root depth and a root-depth graph.
- Standalone 7-day rainfall forecast charts use vertical bars instead of a line chart.

\n## Soil-water capacity (v6.2)\n\nSoil FC and PWP are loaded from `data/thetaFC_WP.xlsx`, sheet `Sheet1`. The user selects one of the nine supplied soil types. For each forecast day:\n\n`Smax(day) = 10 × FC × root_depth_day_cm`\n\n`Smin(day) = 10 × PWP × root_depth_day_cm`\n\n`TAW(day) = Smax(day) − Smin(day)`\n\nThe raw bucket balance is `Sraw = Sprev + P − ETc`. Storage is bounded to `[Smin, Smax]`. Water above Smax is reported as **excess water (runoff/drainage)** because the supplied inputs do not identify how much is surface runoff versus deep drainage. Water below Smin is reported as **soil-water deficit** rather than silently allowing physically impossible storage.\n

## Soil-water balance rule (corrected)

The model treats forecast rainfall as effective rainfall because no separate
infiltration/runoff model is supplied:

- `P_effective = P`
- `Delta S = P_effective - ETc`
- `S_raw = S0 + Delta S`
- `S1 = min(Smax, S_raw)`
- `Excess/Runoff-Drainage = max(0, S_raw - Smax)`
- `Soil Water Deficit = max(0, Smin - S_raw)`

`Smin` is a permanent-wilting-point reference/deficit threshold. The model
does not create water to force storage up to `Smin`.

A change in root-zone capacity can produce a separate `Capacity Adjustment`;
this is not subtracted from rainfall.
"# Android_app" 
