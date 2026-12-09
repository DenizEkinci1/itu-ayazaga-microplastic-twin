# MODEL CARD — Maslak hourly PM10 / NO2 model

> **PM10 is not microplastics.** This model is trained on real PM10 and NO2 measurements from an official air-quality station. PM10 is used as a proxy for coarse airborne particles near the campus, to check how the physical field model responds to wind and atmospheric stability. Nothing here predicts or measures microplastics.

| | |
|---|---|
| Station | İBB Maslak (Istanbul Metropolitan Municipality), ID `6b7a9840-1e13-4045-a79d-0f881c4852ad`, code 0134017, 41.10007 N 29.02450 E, 70 m; suburban background station ≈0.55 km south of the campus reference point |
| Targets | Hourly PM10 (primary) and NO2 (traffic check), µg/m³, as served by the İBB air-quality web service (not the ministry's monthly-validated series) |
| Split | Train: all hours of **2023**. Test: all hours of **2024**. Hours without a target value are dropped (PM10: 8,688 train / 7,924 test; NO2: 8,631 / 8,099) |
| Models | Climatology baseline (2023 mean by month × day type × hour), ridge regression baseline, `HistGradientBoostingRegressor` (main model) |
| Reproduce | `uv run python -m twin.ml` (downloads and caches the data on first run; ≈20 s of training on a laptop with 2 threads) |
| Outputs | `models/maslak_pm10_gradient_boosting.joblib`, `models/maslak_no2_gradient_boosting.joblib`, `models/metadata.json` (features, training period, parameters, scikit-learn version, sha256); `results/maslak_model/` (metrics, report, figures) |

## 1. Features

No lagged or rolling pollutant values are used, so the model explains concentrations from meteorology, traffic and the calendar only.

| Group | Features | Source |
|---|---|---|
| Meteorology | `temperature_2m`, `relative_humidity_2m`, `precipitation`, `wind_speed_10m`, `wind_dir_sin`, `wind_dir_cos`, `boundary_layer_height`, `shortwave_radiation`, `cloud_cover` | ERA5 via the Open-Meteo Historical Weather API (`models=era5`), at the station |
| Stability | `stability_index`: fractional Pasquill class A=0 … F=5 | Computed with the same function as the physical field model (`twin.field.auto_stability_index`: EPA SRDT day table, Pasquill–Turner night table) |
| Antecedent dry period | `dry_days`: days since the last hour with ≥0.254 mm of rain, strictly before the hour, capped at 60 | ERA5 precipitation (AP-42 threshold, as in the field model) |
| Traffic | `traffic_vehicles`, `traffic_speed` | İBB Hourly Traffic Density Data Set, geohash cell **`sxk9u3`** (see §4.1) |
| Calendar | `hour`, `weekday`, `academic_term` (lecture / exam / term break / summer), `is_public_holiday` | Local time (Europe/Istanbul, UTC+3); İTÜ undergraduate academic calendars; Nager.Date |

`hour`, `weekday` and `academic_term` are categorical in the gradient-boosting model and one-hot encoded in the ridge baseline. Missing values are handled natively by gradient boosting and by median imputation plus a missing-value indicator in the ridge baseline.

Hyperparameters were fixed before training (`params.yaml` → `ml.gbm`: learning rate 0.05, 400 iterations, 31 leaves, ≥40 samples per leaf, L2 1.0, no early stopping, fixed seed). Nothing was tuned on the 2024 test set.

## 2. Results (2024 test year)

| Target | Model | R² | RMSE (µg/m³) | MAE (µg/m³) |
|---|---|---|---|---|
| PM10 | climatology | −0.146 | 26.89 | 18.81 |
| PM10 | ridge | 0.143 | 23.25 | 14.79 |
| PM10 | **gradient boosting** | **0.145** | **23.23** | **14.04** |
| NO2 | climatology | −0.229 | 25.67 | 18.67 |
| NO2 | ridge | 0.100 | 21.97 | 15.93 |
| NO2 | **gradient boosting** | **0.086** | **22.14** | **15.85** |

- Both learned models beat climatology clearly; gradient boosting and ridge are close. For NO2, gradient boosting is slightly worse than ridge on R² and RMSE.
- **Generalisation is weak.** On the 2023 training data gradient boosting reaches R² ≈ 0.90 for both targets, but only 0.15 (PM10) and 0.09 (NO2) on 2024. Hourly concentrations at a background station depend strongly on regional transport and episodes that these local features do not describe, and 2024 differs from 2023 in several ways (§4).
- **Sensitivity without boundary-layer height** (not the main model): PM10 R² 0.182, NO2 R² 0.105. The gap in this feature for half of the test year (§4.2) costs some accuracy.
- **Most important features** (permutation importance on 2024, drop in R²): PM10 — boundary-layer height, temperature, dry days, wind direction, radiation, hour; NO2 — wind direction, wind speed, academic term, hour, stability. The traffic features have no measurable importance for either target.

Full numbers: [`results/maslak_model/report.md`](results/maslak_model/report.md) and `metrics.json`.

## 3. Comparison with the physical field model

The partial dependence of the gradient-boosting model on wind speed and stability is compared with the field model (`twin/field.py`) evaluated at the station location, all other inputs fixed at the default 2025 block. Curves are normalised to 1 at 3 m/s and at class D. Figure: [`results/maslak_model/response_wind_stability.png`](results/maslak_model/response_wind_stability.png).

| Curve | wind 1 m/s | wind 6 m/s | wind 9 m/s | class A | class F |
|---|---|---|---|---|---|
| NO2, gradient boosting (data) | 1.01 | 0.79 | 0.56 | 0.92 | 1.14 |
| PM10, gradient boosting (data) | 0.95 | 0.91 | 0.90 | 0.99 | 1.05 |
| Field model, local sources | 1.33 | 0.79 | 0.60 | 0.69 | 1.28 |
| Field model, including background | 1.06 | 0.96 | 0.93 | 0.94 | 1.05 |

- **NO2, a locally emitted gas, follows the field model's local-source dilution above 3 m/s** (0.79 vs 0.79 at 6 m/s, 0.56 vs 0.60 at 9 m/s). Below 3 m/s the data show no further increase, whereas the field model rises by a third; the field model's 1 m/s wind floor and the lack of regional stagnation episodes in the features both play a role.
- **Stability has the expected sign in the data** (stable > unstable) but a weaker effect than the field model's local term: NO2 F/A = 1.24 versus 1.86 for the local sources.
- **PM10 responds only weakly to wind and stability**, like the field model when the constant background is included. This is consistent with a background station where much PM10 is regional; it also means that this station cannot test the strong local-source response the field model predicts at the roadside gates. The 5/15/40 m roadside transect in [`PARAMETERS.md`](PARAMETERS.md) §4 remains the direct test.
- Partial dependence shows associations learned from correlated observational data, not causal effects.

## 4. Data issues and limitations

1. **Traffic cell.** The İBB traffic data set has no records for the station's own geohash cell `sxk9u6` (none in 2023, 2024 or January 2025). The model uses the nearest neighbouring cell with ≥80% hourly coverage in both years: `sxk9u3`, whose nearest edge is 24 m from the station (coverage 89% in 2023, 84% in 2024). Its roads are not necessarily the roads next to the station inlet.
2. **Boundary-layer height gap.** The Open-Meteo ERA5 archive has no boundary-layer height for 1 January–30 June 2024 UTC (4,368 hours). The feature was kept as contracted; about 46% of the test hours have it missing. See the sensitivity result in §2.
3. **Shift between 2023 and 2024.**
   - The İBB traffic count in the chosen cell rises from 77 to 133 vehicles per hour on average (+72%) between the years, while speeds are almost unchanged. The count comes from location data of vehicles, so this probably reflects more data-providing vehicles rather than a real 72% rise in traffic; the model cannot tell the two apart.
   - Mean NO2 rises from 20.9 to 27.1 µg/m³, mostly in January–April 2024, which is above any level seen in early 2023. The reason (emissions, weather patterns or the instrument) is not known from these data.
4. **Spring 2023 teaching mode.** After the 6 February 2023 earthquakes, the spring 2023 term started on 20 February by distance education (YÖK decision); from 3 April students could also attend in person ([Medyascope](https://medyascope.tv/2023/02/17/yok-baskani-ozvar-acikladi-universitelerde-bahar-donemi-20-subatta-uzaktan-egitimle-basliyor-hibrit-egitim-nisan-basinda-degerlendirilecek/), [NTV](https://www.ntv.com.tr/egitim/yok-baskani-ozvar-bahar-donemi-20-subatta-baslayacak,ztnpl9YjqUCGuupMFDuCgQ)). The `academic_term` label does not encode this, so campus activity in the 2023 "lecture" period differs from 2024.
5. **Unvalidated hourly data.** The İBB web service gives the hourly values it publishes; they are not the ministry's monthly-validated series and can contain outliers or gaps (e.g. early May 2024).
6. **One station, two years.** The model describes this station only and should not be applied elsewhere or to other years without re-evaluation.
7. **ERA5 resolution.** ERA5 is a ≈30 km reanalysis; it does not resolve the Kağıthane valley or campus-scale flow.

## 5. Intended use

- **Use:** to check whether the wind and stability response of the physical field model is plausible at a nearby real station, and as a documented, reproducible baseline for later work with on-campus measurements.
- **Do not use:** to predict microplastic concentrations; for health or regulatory decisions; to forecast air quality (the model uses observed weather, not forecasts).

## 6. Security and licences

- The model files are pickled scikit-learn objects (`joblib`). Loading a pickle can run arbitrary code: load them only from a trusted copy of this repository, with the scikit-learn version recorded in `models/metadata.json`. `tests/test_ml.py` checks their sha256 and that they reproduce the reported test metrics.
- Models and results: CC BY 4.0. They are derived from İBB Open Data (İBB Open Data Licence v1.0), ERA5 via Open-Meteo (CC BY 4.0, Copernicus) and Nager.Date. Required attribution texts: [`DATA_LICENSE.md`](DATA_LICENSE.md). İBB does not endorse or support this work.
