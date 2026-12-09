# MODEL CARD — Maslak hourly PM10 / NO2 model

> **PM10 is not microplastics.** This model is trained on real PM10 and NO2 measurements from an official air-quality station. PM10 is used as a proxy for coarse airborne particles near the campus, to check how the physical field model responds to wind and atmospheric stability. Nothing here predicts or measures microplastics.

| | |
|---|---|
| Station | İBB Maslak (Istanbul Metropolitan Municipality), ID `6b7a9840-1e13-4045-a79d-0f881c4852ad`, code 0134017, 41.10007 N 29.02450 E, 70 m; suburban background station ≈0.55 km south of the campus reference point |
| Targets | Hourly PM10 (primary) and NO2 (traffic check), µg/m³, as served by the İBB air-quality web service (not the ministry's monthly-validated series) |
| Split | Train: all hours of **2023**. Test: all hours of **2024**. Hours without a target value are dropped (PM10: 8,688 train / 7,924 test; NO2: 8,631 / 8,099) |
| Models | Climatology baseline (2023 mean by month × day type × hour), ridge regression baseline, `HistGradientBoostingRegressor` (main model) |
| Reproduce | `uv run python -m twin.ml` from a fresh clone (uses the committed data in `data/raw/maslak/` or downloads it; ≈20 s of training on a laptop with 2 threads). `tests/test_ml.py` checks that a refit gives exactly the committed models |
| Outputs | `models/maslak_pm10_gradient_boosting.joblib`, `models/maslak_no2_gradient_boosting.joblib`, `models/metadata.json` (features, training period, parameters, scikit-learn version, sha256); `results/maslak_model/` (metrics, report, figures) |

## 1. Features

No lagged or rolling pollutant values are used, so the model explains concentrations from meteorology, traffic and the calendar only.

| Group | Features | Source |
|---|---|---|
| Meteorology | `temperature_2m`, `relative_humidity_2m`, `precipitation`, `wind_speed_10m`, `wind_dir_sin`, `wind_dir_cos`, `boundary_layer_height`, `shortwave_radiation`, `cloud_cover` | ERA5 via the Open-Meteo Historical Weather API (`models=era5`), requested at the station; Open-Meteo uses the ERA5 grid point 41.0 N 29.0 E (recorded in `models/metadata.json`) |
| Stability | `stability_index`: fractional Pasquill class A=0 … F=5 | Computed with the same function as the physical field model (`twin.field.auto_stability_index`: EPA SRDT day table, Pasquill–Turner night table) |
| Antecedent dry period | `dry_days`: days since the last hour with ≥0.254 mm of rain, strictly before the hour, capped at 60 | ERA5 precipitation (AP-42 threshold, as in the field model), from 2 Nov 2022 so that early January 2023 uses real earlier rain |
| Traffic | `traffic_vehicles`, `traffic_speed` | İBB Hourly Traffic Density Data Set, geohash cell **`sxk9u3`** (see §4.1) |
| Calendar | `hour`, `weekday`, `academic_term` (lecture / exam / term break / summer), `is_public_holiday` | Local time (Europe/Istanbul, UTC+3); İTÜ undergraduate academic calendars; Nager.Date |

`hour`, `weekday` and `academic_term` are categorical in the gradient-boosting model and one-hot encoded in the ridge baseline. Missing values are handled natively by gradient boosting and by median imputation plus a missing-value indicator in the ridge baseline.

Hyperparameters were fixed before training (`params.yaml` → `ml.gbm`: learning rate 0.05, 400 iterations, 31 leaves, ≥40 samples per leaf, L2 1.0, no early stopping, fixed seed). Nothing was tuned on the 2024 test set.

## 2. Results (2024 test year)

| Target | Model | R² | RMSE (µg/m³) | MAE (µg/m³) |
|---|---|---|---|---|
| PM10 | climatology | −0.146 | 26.89 | 18.81 |
| PM10 | ridge | 0.126 | 23.49 | 15.34 |
| PM10 | **gradient boosting** | **0.142** | **23.26** | **14.06** |
| NO2 | climatology | −0.229 | 25.67 | 18.67 |
| NO2 | ridge | 0.088 | 22.11 | 16.11 |
| NO2 | **gradient boosting** | **0.069** | **22.35** | **15.99** |

- Both learned models beat climatology clearly; gradient boosting and ridge are close. For NO2, gradient boosting is slightly worse than ridge.
- **Generalisation is weak.** On the 2023 training data gradient boosting reaches R² ≈ 0.90 for both targets, but only 0.14 (PM10) and 0.07 (NO2) on 2024. Hourly concentrations at a background station depend strongly on regional transport and episodes that these local features do not describe, and 2024 differs from 2023 in several ways (§4).
- **Sensitivity without boundary-layer height** (not the main model): PM10 R² 0.177, NO2 R² 0.100 — better than the main model. The training year has no missing boundary-layer height, so the model never learned what to do with a missing value; scikit-learn's gradient boosting then sends every missing test value down the branch that held more training samples. About 46% of the test hours are affected (§4.2).
- **Permutation importance** (on 2024, drop in R²): PM10 — boundary-layer height 0.094, dry days, wind direction, temperature, radiation, hour; NO2 — wind direction 0.114, wind speed 0.086, academic term 0.068, hour, stability. The boundary-layer value for PM10 is computed on a column that is missing for 46% of the test hours (shuffling also moves missing values into rows that had a value), so it should be read with that caveat. The traffic features have no measurable importance for either target.
- **Negative importances show the shift between the years:** shuffling `temperature_2m` *improves* the NO2 prediction for 2024 (−0.079), and shuffling `academic_term` improves PM10 (−0.025). The relationships the model learned for these features in 2023 do not hold in 2024.

Full numbers: [`results/maslak_model/report.md`](results/maslak_model/report.md) and `metrics.json`.

## 3. Comparison with the physical field model

The partial dependence of the gradient-boosting model on wind speed and on stability is compared with the field model (`twin/field.py`) evaluated at the station location. The field model's base is the mid-range slider scenario built from `params.yaml` alone, so the comparison is reproducible from a fresh clone. Its wind curve is computed at a fixed stability class D and its stability curve at a fixed wind of 3 m/s. Because the field model's response depends strongly on where the sources lie relative to the station, every field-model value is averaged over wind direction, weighted by how often each direction occurred at the station in 2024 (ERA5, 36 bins of 10°; north-east winds dominate). This matches the data curves, which vary one feature while every other feature, wind direction included, keeps its observed 2024 value. All curves are normalised to 1 at 3 m/s and class D. Figure: [`results/maslak_model/response_wind_stability.png`](results/maslak_model/response_wind_stability.png).

| Curve | wind 1 m/s | wind 6 m/s | wind 9 m/s | stability A | stability F | F/A |
|---|---|---|---|---|---|---|
| PM10, gradient boosting | 0.98 | 0.92 | 0.89 | 0.99 | 1.07 | 1.08 |
| NO2, gradient boosting | 1.00 | 0.78 | 0.56 | 0.90 | 1.13 | 1.26 |
| Field model, local sources | 1.19 | 0.67 | 0.49 | 0.65 | 1.32 | 2.03 |
| Field model, incl. background | 1.05 | 0.91 | 0.86 | 0.90 | 1.09 | 1.21 |

- **NO2, a locally emitted gas, falls with wind as the field model's local term does, a little less steeply:** 0.78 and 0.56 at 6 and 9 m/s, against 0.67 and 0.49. A plausible reason is that part of the NO2 at Maslak comes from further away and is diluted less. Below 3 m/s the data show no further rise, whereas the field model's local term rises by 19%; the field model's 1 m/s wind floor and the lack of regional stagnation episodes in the features both play a role.
- **Stability has the expected sign in the data** (stable > unstable) but a weaker effect than the field model's local term: NO2 F/A 1.26 against 2.03. For single wind directions the field model's local F/A ranges from 1.21 to 2.83, so the data lie at the low end of that range.
- **PM10 responds only weakly to wind and stability** (F/A 1.08; 0.89 at 9 m/s), closer to the field model with its constant background included (F/A 1.21; 0.86 at 9 m/s). That curve depends on how large the mid-range local emissions are relative to the fixed background, so the match is indicative only. This is consistent with a background station where much PM10 is regional; it also means that this station cannot test the strong local-source response the field model predicts at the roadside gates. The 5/15/40 m roadside transect in [`PARAMETERS.md`](PARAMETERS.md) §4 remains the direct test.
- Partial dependence shows associations learned from correlated observational data, not causal effects. In the data, `stability_index` is itself computed from wind, radiation and cloud cover, so varying it alone creates combinations that do not occur (for example class F in full sunshine); the stability curve is an extrapolation in those regions.

## 4. Data issues and limitations

1. **Traffic cell.** The İBB traffic data set has no records for the station's own geohash cell `sxk9u6` (none in 2023, 2024 or January 2025). The model uses the nearest neighbouring cell with ≥80% hourly coverage in both years: `sxk9u3`, whose nearest edge is 24 m from the station (coverage 89% in 2023, 84% in 2024). Its roads are not necessarily the roads next to the station inlet. The selection uses the coverage of the traffic feature in both years, not the targets.
2. **Boundary-layer height gap.** The Open-Meteo ERA5 archive has no boundary-layer height for 1 January–30 June 2024 UTC (4,368 hours). The feature was kept as contracted; about 46% of the test hours have it missing, and none of the training hours. See the sensitivity result and its explanation in §2.
3. **Shift between 2023 and 2024.**
   - The İBB traffic count in the chosen cell rises from 77 to 133 vehicles per hour on average (+72%) between the years, while speeds are almost unchanged. The count comes from location data of vehicles, so this probably reflects more data-providing vehicles rather than a real 72% rise in traffic; the model cannot tell the two apart.
   - Mean NO2 rises from 20.9 to 27.1 µg/m³, mostly in January–April 2024, which is above any level seen in early 2023. The reason (emissions, weather patterns or the instrument) is not known from these data.
4. **Spring 2023 teaching mode.** After the 6 February 2023 earthquakes, the spring 2023 term started on 20 February by distance education (YÖK decision); from 3 April students could also attend in person ([Medyascope](https://medyascope.tv/2023/02/17/yok-baskani-ozvar-acikladi-universitelerde-bahar-donemi-20-subatta-uzaktan-egitimle-basliyor-hibrit-egitim-nisan-basinda-degerlendirilecek/), [NTV](https://www.ntv.com.tr/egitim/yok-baskani-ozvar-bahar-donemi-20-subatta-baslayacak,ztnpl9YjqUCGuupMFDuCgQ)). The `academic_term` label does not encode this, so campus activity in the 2023 "lecture" period differs from 2024.
5. **Unvalidated hourly data.** The İBB web service gives the hourly values it publishes; they are not the ministry's monthly-validated series and can contain outliers or gaps (e.g. early May 2024).
6. **One station, two years.** The model describes this station only and should not be applied elsewhere or to other years without re-evaluation.
7. **ERA5 resolution.** ERA5 is a ≈30 km reanalysis (grid point 41.0 N 29.0 E, ≈11 km from the station); it does not resolve the Kağıthane valley or campus-scale flow.

## 5. Intended use

- **Use:** to check whether the wind and stability response of the physical field model is plausible at a nearby real station, and as a documented, reproducible baseline for later work with on-campus measurements.
- **Do not use:** to predict microplastic concentrations; for health or regulatory decisions; to forecast air quality (the model uses observed weather, not forecasts).

## 6. Security and licences

- The model files are pickled scikit-learn objects (`joblib`). Loading a pickle can run arbitrary code: load them only from a trusted copy of this repository, with the scikit-learn version recorded in `models/metadata.json`. `tests/test_ml.py` checks their sha256 and that they reproduce the reported test metrics.
- Models and results: CC BY 4.0. They are derived from İBB Open Data (İBB Open Data Licence v1.0), ERA5 via Open-Meteo (CC BY 4.0, Copernicus) and Nager.Date. Required attribution texts: [`DATA_LICENSE.md`](DATA_LICENSE.md). İBB does not endorse or support this work.
