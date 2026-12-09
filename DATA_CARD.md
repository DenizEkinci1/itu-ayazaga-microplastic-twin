# DATA CARD — Ayazağa Microplastic Twin, 2025 (SYNTHETIC)

> **This dataset is SYNTHETIC.** No microplastic value was measured. The dataset was generated from the literature and real input data to test the instrument and the data pipeline. It cannot be reported as a scientific finding; it is a starting point for comparison with, and calibration against, real measurements.

| | |
|---|---|
| Coverage | İTÜ Ayazağa campus (Sarıyer/Maslak, Istanbul), the **9 points** marked on the user's photograph |
| Time | **2025-04-01 → 2025-06-30** (spring) and **2025-10-01 → 2025-12-31** (winter), Europe/Istanbul, fixed UTC+3 (no daylight saving time) |
| Resolution | The model runs **hourly** internally; the output is in **4-hour blocks** (00, 04, 08, 12, 16, 20). Concentrations are block means, counts are block totals, balances are end-of-block values |
| Size | 183 days × 6 blocks = 1,098 blocks; point tables × 9 = 9,882 rows |
| Reproduction | `uv run python -m twin.fetch` (once, needs network) → `uv run python -m twin.build` (offline, seed 20250401; the same seed gives byte-identical output). The raw inputs are not distributed with the repository; the build also needs `models/maslak_pm10_2025_hourly.csv`, which `uv run python -m twin.ml_data` and `uv run python -m twin.calibration` create locally |
| Validation | `uv run pytest` and `output/reports/validation.md` (all checks PASS) |

## 1. Points

| # | Point | Type | Elevation (m) | Traffic / people / vehicle coefficient | Tree cover |
|---|---|---|---|---|---|
| 1 | Akademik Gate | Vehicle gate | 97 | 3.0 / 0.3 / 1.0 | 0.35 |
| 2 | Arı Gate | Pedestrian gate (turnstiles) | 117 | **5.0** / 3.0 / 0 | 0.15 |
| 3 | 1773 Gate (Katar St.) | Vehicle gate | 143 | 3.5 / 0.5 / 1.0 | 0.15 |
| 4 | Vadi Dormitories | Dormitory (4 blocks × ~480 = 1,920 residents) | 131 | 1.0 / 2.0 / 0.3 | 0.60 |
| 5 | Library / café / sports hall | Student hub | 97 | **1.0** / **4.0** / 0.3 | 0.30 |
| 6 | Faculty of Chemical and Metallurgical Engineering | Faculty + car park | 108 | 1.2 / 2.0 / 0.6 | 0.30 |
| 7 | MEMTEK | Laboratory | 88 | 0.8 / 0.6 / 0.3 | 0.40 |
| 8 | Pond (Gölet) | Open water (≈32,100 m², mean depth ≈3.7 m) | 87 | 0.2 / 0.8 / 0 | 0.55 |
| 9 | Etiler Gate | Vehicle gate (valley floor) | 30 | 2.0 / 0.3 / 1.0 | 0.65 |

- **Coordinates:** the photograph was fitted to the gate and building positions in OSM with an affine transform; error 11–59 m.
- **Elevations:** from Copernicus DEM GLO-90.
- **Coefficients:** labelled `ASSUMPTION`; set from the ratios given by the user (Arı Gate traffic 5×, library 1×; the highest people coefficient at the library).

## 2. Tables

The same tables are written in three formats:
- `output/parquet/`: typed primary data; the recommended format for analysis.
- `output/csv/`: standard CSV (comma separator, dot decimal, 4 decimal places, UTF-8, ISO 8601 timestamps). For Python and R.
- `output/csv_excel_tr/`: optional CSV for Excel with a Turkish locale (`;` separator, `,` decimal, UTF-8 BOM, timestamps `YYYY-MM-DD HH:MM`). Columns open as numbers on double-click.

Boolean fields (`below_lod`, `is_water`, etc.) are written as `True/False` in the standard CSV and `1/0` in the Turkish-locale Excel CSV. An empty cell means no value (for example `mp_measured` below the LOD).

| Table | Key | Content | Source type |
|---|---|---|---|
| `points` | point_id | Coordinates, elevation, coefficients | Photograph + OSM + DEM (real) + ASSUMPTION |
| `calendar_2025` | date | Public holidays, religious holidays, holiday eves, İTÜ term, day type, Friday noon prayer time, event flags | **Real** (Nager.Date, İTÜ Registrar's academic calendar, Diyanet method) |
| `events_2025` | event_id | 25 scraped events (with source URL) + 18 synthetic (`synthetic_event=true`) | Real + synthetic |
| `meteo_points` | block_start, point_id | Temperature (elevation-corrected), humidity, precipitation, pressure, boundary layer, wind (canopy/leaf-corrected), leaf area index | **Real** Open-Meteo 2025 + corrections |
| `traffic_mainroad` | block_start | İBB probabilistic vehicle count, speed, estimated true volume, traffic index | Synthetic **calibrated to İBB 2024–2025 data** |
| `campus_vehicles` | block_start | Entries/exits per gate (1, 3, 9, İstinye), vehicles inside, rejected entries | Synthetic |
| `turnstile_people` | block_start | Arı Gate turnstile entries/exits and balance | Synthetic |
| `campus_population` | block_start | Dormitory, staff housing, base population, turnstile balance, total population (mean and end of block), arrivals by car | Synthetic |
| `people_points` | block_start, point_id | People around the point (~50 m), activity index, person-hours | Synthetic |
| `microplastics` | block_start, point_id | `mp_true` (MP/m³), source contributions, all factor multipliers, dry/wet deposition, µg/m³, sensor count, `mp_measured`, `below_lod` | Synthetic |
| `pond_water` | block_start | Pond water MP/L, inputs (dry, wet, runoff), settling and outflow loss | Synthetic |
| `buildings` | building_id | 387 OSM buildings (188 inside the campus, `in_campus`), height, floors, footprint, use, polygon (WKT), height source (`source`) | User's OSM export; height: 11 buildings OSM `height`, 107 buildings floors × 3.2 m, 269 buildings ASSUMPTION by type |

**Reports** (`output/reports/`):
- `validation.md`
- `literature_comparison.csv`
- `traffic_calibration.json`
- `assumptions.csv` (111 ASSUMPTION parameters)

**Plots** (`output/plots/`): 8 PNG files (`01_diurnal_profiles.png` … `08_measured_vs_true.png`).

## 3. Which parts come from real data?

| Input | Source | Note |
|---|---|---|
| Meteorology | Open-Meteo Historical API, hourly 2025 (ERA5-based; grid cell 41.09 N / 29.06 E, 117 m) | A single grid cell; differences between points come from corrections, not measurements |
| Regional background level | İBB Maslak air-quality station, hourly PM10 2025 (İBB air-quality web service; `data/raw/maslak/ibb_aq_maslak_2025.csv`) | 97.2% of the dataset hours measured; the remaining hours are filled by the calibration model (`models/maslak_pm10_2025_hourly.csv`). PM10 is not microplastics: only its relative level (PM10 / 2023–2024 mean) scales the literature background |
| Elevation | Open-Meteo Elevation (Copernicus DEM GLO-90) | |
| Traffic | İBB Hourly Traffic Density Data Set, geohash `sxk9u7` (Arı Gate cell): 2024 January, April–June, October–December and **January 2025** | Only January is published for 2025. 2025 values = 2024 same-month profile (day class × hour) × January 2024→2025 ratio (1.074) + negative binomial noise estimated from 2024 residuals |
| Traffic hold-out test | Real January 2025 data | Hourly r = 0.90; diurnal profile r = 0.98; mean absolute percentage error 17.6% |
| Public holidays | Nager.Date 2025 and 2024; holiday-eve dates from Law No. 2394 | |
| Academic calendar | İTÜ Registrar's undergraduate calendars 2024-25 and 2025-26; 2025 summer term | Midterm week and make-up exam dates are not in the calendar |
| Friday noon prayer time | AlAdhan method 13 (Diyanet method), campus coordinates | Matches Diyanet Istanbul times within ±1 min (checked) |
| Events | etkinlik.itu.edu.tr (IDs 2470–2720 scanned) | Ayazağa and in-person events only. 85 IDs permanently return HTTP 500 (unpublished). Attendance is assumed by event type |
| Gates, roads, dormitories | OpenStreetMap (Overpass) | |

## 4. Model summary

- **Vehicle and pedestrian flows:** cohort simulation. Each arrival leaves after a lognormal dwell time; at the forced exit hour (vehicles 03:00, pedestrians 02:00) everyone is outside. Entries are rejected when capacity is full. The balance is therefore consistent for every hour: `balance(t) = balance(t−1) + entries − exits`. It is never negative and falls to its floor at night (staff-housing vehicles for cars, 0 for the turnstiles).
- **Additional flows:** Friday prayer (arrivals 30 min before the noon prayer, departures 40 min after), events, holiday-eve afternoons and the daily commute of staff-housing residents are modelled separately.
- **Population:** `total = base (dormitory + staff housing residents on campus) + Arı Gate turnstile balance`.
  - Dormitory occupancy falls from 95% to 15% at the end of June (after finals and the graduation design project exams), and also drops during the Feast of Sacrifice (Kurban Bayramı).
- **Microplastics:** every multiplier is a separate column in the table.

  `C = [C_bg · f_PM10 + (k_traffic·traffic·f_direction + k_people·activity + k_vehicle·vehicles) · f_wind · f_boundary_layer · f_T · f_humidity · f_wet · f_water · f_washoff] · f_leaf · ε`

  - The regional background follows the **measured** coarse-particle level of the same hour: `f_PM10 = PM10 / PM10_ref`, with PM10 from the İBB Maslak station in 2025 (97% of the hours measured; the rest filled by the calibration model) and PM10_ref = 29.5 µg/m³, the 2023–2024 mean. Column `f_bg_pm10` (block mean 0.93, range 0.09–3.85). The measured series already contains the effects of temperature and rain scavenging, so no modelled temperature or washout factor is applied to the background. The proportional link to microplastics is an assumption; see [`MODEL_CARD.md`](MODEL_CARD.md) §7.
  - Traffic, people and temperature raise the concentration.
  - Wind dilutes it.
  - Rain washes the local sources out immediately and wets the road surface; the effect decays within hours.
  - Leaves capture microplastics. Leaf fall reduces this capture, and wind under the canopy also increases.
  - When the wind blows from the road to the point, the point is downwind and the traffic contribution increases.
- **Sensor:** 8 L/min (0.48 m³/h) samples 1.92 m³ of air in 4 hours. Counts are Poisson-distributed; blank contamination is added and then corrected. The limit of detection is ≈1.4 MP/m³. Below the LOD, `mp_measured` is left empty, `below_lod=true` is written, and `mp_measured_lod_sub` = LOD/2 is also provided.
- **Pond:** a mass balance. Inputs: dry deposition (v_d = 10 m/h), wet deposition and runoff delayed by 3 hours. Losses: settling to the bottom (5 m/day, depth 3.74 m) and outflow for irrigation (90,000 m³/year). Closure error 1e-14.

## 5. Summary results

| Point | Mean MP/m³ | 95th percentile | Below LOD |
|---|---|---|---|
| 2 Arı Gate | 5.02 | 11.5 | 12% |
| 3 1773 Gate | 4.04 | 9.6 | 16% |
| 1 Akademik Gate | 3.88 | 9.0 | 20% |
| 9 Etiler Gate | 3.42 | 7.9 | 21% |
| 6 Chemical and Metallurgical Eng. | 2.67 | 5.8 | 28% |
| 5 Library | 2.58 | 5.5 | 30% |
| 4 Vadi Dormitories | 2.26 | 5.0 | 36% |
| 7 MEMTEK | 2.11 | 4.5 | 38% |
| 8 Pond | 1.44 | 3.2 | 53% |

- **Rain effect (counterfactual, local sources only):** ×0.65 in the rain hour, ×0.79 1–6 hours later, ×0.94 7–12 hours later. The measured background already contains that hour's rain scavenging and cannot be separated from it, so it is the same in the counterfactual.
- **Season:** June/December ratio 1.06 (the measured background is higher in December, which offsets most of the warm-season rise of the local sources).
- **Pond water:** mean 0.09 MP/L; at most 0.44 MP/L after rain.
- **Total deposition:** about 775 MP/m²/day (Ningbo: 474 ± 349).

## 6. Known limitations

1. **No microplastic value was measured.** No outdoor airborne-microplastic measurement in Istanbul was found; the only local reference is a metro platform (indoor). The level was set for the ≥10–20 µm microscopy/FTIR regime. For an instrument measuring another size range, `microplastics.background` and the `k_*` parameters must be recalibrated.
2. **Night/day ratio 0.49.** Yoo et al. 2026 found night ≈60% higher for <10 µm particles. In this dataset local sources dominate the coarse fraction, so night is lower. This is a deliberate difference from the literature.
3. **Meteorology comes from a single ERA5 grid cell.** Differences between points come only from elevation (6.5 K/km), canopy and leaf (Heisler 1990) and pond corrections. Micro-scale flow (buildings, valley channelling) is not modelled.
4. **Traffic covers only the Arı Gate cell.** The İBB count is a location-data based count of unique vehicles; the true volume is given in a separate column with an assumed multiplier (≈15.3; 6 lanes × 1,900 veh/h/lane × 0.70 / 2024 99th percentile). Traffic at the other points is derived as main-road traffic × the user coefficient. Real İBB data for April–June and October–December 2025 is not published.
5. **No gate or turnstile counts were found.** Daily entry levels (vehicles 5,000, Arı Gate 9,000), gate shares, dwell times, the number of staff-housing households (250) and capacities (5,000 vehicles, 25,000 people) are `ASSUMPTION`. Full list: `output/reports/assumptions.csv`.
6. **Event attendance is assumed.** İTÜFEST was not added because no source confirmed that it took place in 2025; the İTÜ Stadium concert on 30.07.2025 is out of scope. Multi-day "programme" entries were not added to daily crowds.
7. **Pond depth is derived.** Capacity (120,000 m³, press information) / area (≈32,100 m² from the photograph) = 3.74 m. There is no bathymetry. Catchment area, runoff coefficient and the microplastic concentration in runoff are assumptions.
8. **The building layer is not used in the 2025 dataset.** The 2025 point model has no building shading or canyon effect; buildings appear only in the 3-D video. The field model of the scenario interface (section 9) uses buildings as morphology (λp, λf, Macdonald d and z0). The height of 70% of the buildings is assumed by type.
9. **Georeferencing error 11–59 m.** The error is largest at the library point (59 m).

## 7. Licence and attribution

- **Code:** MIT. **Synthetic data and documentation:** CC BY 4.0.
- **Input data:** İBB Open Data Licence v1.0, Open-Meteo (CC BY 4.0), Copernicus (ERA5, CAMS, DEM), OpenStreetMap (ODbL), Nager.Date, AlAdhan, İTÜ event and academic calendar pages. Licence and required attribution text for every file: [`DATA_LICENSE.md`](DATA_LICENSE.md).
- **Literature:** all sources are in `LITERATURE.md`. The source of every parameter is written on its line in `params.yaml`.

## 8. Presentation videos (`output/video/`)

- `ayazaga_microplastics_2025.mp4`: 2-D map animation with an information panel and a "synthetic data" notice.
- `flow_model_3d.mp4`: 3-D flow visualisation (PyVista), ≈42 s, 1920×1080. The 188 campus buildings in 3-D, a month–year label at the top left; wind and concentration blend smoothly between blocks. The right panel (PyVista Chart2D) shows the weekly course and current value of temperature, campus population, main-road traffic (estimated veh/h), wind speed, precipitation and the 9-point mean microplastic concentration. To regenerate: `uv run python -m twin.flow3d`.
  - **Model:** a diagnostic wind field; **not WRF**. A log profile, ridge speed-up, terrain following and canopy/leaf reduction are applied to the ERA5 wind (Open-Meteo 2025). Terrain comes from the Copernicus DEM; the canopy is derived from green areas in the OSM tiles.
  - **Particles:** released from the 9 points in proportion to `mp_true`. Turbulence, settling and wet deposition (faster in rain) are applied.
  - **Time compression:** time is visually compressed (a 40 s wind path per sub-frame). Particle density is a qualitative indicator, not a quantitative flux.
  - **Suggested wording for presentations:** "Diagnostic flow model with ERA5 wind and terrain data; synthetic microplastic data."

## 9. Scenario interface and field model (`twin/app.py`, `twin/field.py`)

- **What:** the airborne-microplastic field on a 25 m grid (89 × 60 cells) over a 3-D model of Ayazağa, plus the sampling points. When a slider changes, the field is recomputed in typically 10–20 ms (measured maximum ≈33 ms, machine-dependent). To run: `uv run python -m twin.app`. Opens on 127.0.0.1 only. It keeps no scenario log; points added, renamed or deleted in the interface are written to `output/ui_points.json` (not in git). These points affect only the interface; the 2025 dataset is generated with the 9 points in `params.yaml`.
- **Label:** "Model estimate — testable hypothesis, not a measurement". Equations, sources and the instrument validation design are in `PARAMETERS.md`.
- **Relation to the 2025 dataset:** the interface loads the 2025 block inputs (meteorology, main-road traffic and speed, population, campus vehicles, pond water, CAMS pollen). The microplastic output comes from the new field model; the 2025 tables are not regenerated.
- **Additional raw data:**
  - `data/raw/cams_2025.json` holds two API responses:
    - `cams_pollen`: CAMS European pollen (alder, birch, grass, mugwort, olive, ragweed; grains/m³, hourly).
    - `era5_radiation_cloud`: ERA5 shortwave radiation, total and low cloud cover (input to the stability class).

    Both come from Open-Meteo (CC BY 4.0) and were fetched with `uv run python -m twin.fetch`. Despite its name, the file also carries the ERA5 part; this was chosen because a separate file would have changed the file scope of the task contract.
  - `data/raw/osm_layers.json`: roads, traffic nodes, water and sports areas (Overpass, 27.09.2026).
- **Cache:** `data/cache/layers.npz` is rebuilt from the sha256 digest of its inputs; it is not in git.
- **All 2025 blocks (1,098), field model (calibrated mode, the interface default) vs 2025 point model means (MP/m³):**

| Point | Field model | Point model (2025 dataset) |
|---|---|---|
| Akademik Gate | 2.58 | 3.88 |
| Arı Gate | 13.04 | 5.02 |
| 1773 Gate | 8.72 | 4.04 |
| Vadi Dormitories | 2.36 | 2.26 |
| Library | 2.80 | 2.58 |
| Chemical and Metallurgical Eng. | 3.59 | 2.67 |
| MEMTEK | 1.70 | 2.11 |
| Pond | 1.51 | 1.44 |
| Etiler Gate | 2.43 | 3.42 |

  The 9-point mean is 4.30 MP/m³ (target 1–10; 4.32 in literature mode). The extremes of the ranking are preserved: per block, Arı Gate is highest in 1,072 of 1,098 blocks and the pond is lowest in 1,024.

  **Deliberate difference:** at the roadside gates (Arı Gate, 1773 Gate) the field model gives 2–3 times the point-model value. Sources are derived from physical emission factors (EMEP tyre wear, AP-42 road dust); Arı Gate is ≈13 m from the main road and no free calibration multiplier is used. This is a prediction to be tested directly by the 5/15/40 m roadside transect in `PARAMETERS.md` §4.
- **Stability distribution (2025, nearest letter of the fractional class):** D 28%, F 26%, E 19%, C 18%, B 8%, A 1%.
