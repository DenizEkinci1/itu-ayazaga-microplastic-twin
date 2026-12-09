# MODEL CARD — Maslak hourly PM10 / NO2 model

> **PM10 is not microplastics.** This model is trained on real PM10 and NO2 measurements from an official air-quality station. PM10 is used as a proxy for coarse airborne particles near the campus, to check how the physical field model responds to wind and atmospheric stability. Nothing here predicts or measures microplastics.

| | |
|---|---|
| Station | İBB Maslak (Istanbul Metropolitan Municipality), ID `6b7a9840-1e13-4045-a79d-0f881c4852ad`, code 0134017, 41.10007 N 29.02450 E, 70 m; suburban background station ≈0.55 km south of the campus reference point |
| Targets | Hourly PM10 (primary) and NO2 (traffic check), µg/m³, as served by the İBB air-quality web service (not the ministry's monthly-validated series) |
| Split | Train: all hours of **2023**. Test: all hours of **2024**. Hours without a target value are dropped (PM10: 8,688 train / 7,924 test; NO2: 8,631 / 8,099) |
| Models | Climatology baseline (2023 mean by month × day type × hour), ridge regression baseline, `HistGradientBoostingRegressor` (main model) |
| Reproduce | `uv run python -m twin.ml` (downloads the data to `data/raw/maslak/` on first run, as the data are not distributed with the repository; ≈20 s of training on a laptop with 2 threads). `tests/test_ml.py` checks that a refit gives exactly the committed models |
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

The partial dependence of the gradient-boosting model on wind speed and on stability is compared with the field model (`twin/field.py`) evaluated at the station location, with **literature parameters only** (`calibrated=False`): this section checks the uncalibrated physics; §7 describes the calibration that follows from it. The field model's base is the mid-range slider scenario built from `params.yaml` alone, so the comparison is reproducible from a fresh clone. Its wind curve is computed at a fixed stability class D and its stability curve at a fixed wind of 3 m/s. Because the field model's response depends strongly on where the sources lie relative to the station, every field-model value is averaged over wind direction, weighted by how often each direction occurred at the station in 2024 (ERA5, 36 bins of 10°; north-east winds dominate). This matches the data curves, which vary one feature while every other feature, wind direction included, keeps its observed 2024 value. All curves are normalised to 1 at 3 m/s and class D. Figure: [`results/maslak_model/response_wind_stability.png`](results/maslak_model/response_wind_stability.png).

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

- **Use:** to check whether the wind and stability response of the physical field model is plausible at a nearby real station, to calibrate the field model's background and stability sensitivity (§7), and as a documented, reproducible baseline for later work with on-campus measurements.
- **Do not use:** to predict microplastic concentrations directly (only the relative PM10 level is used, §7); for health or regulatory decisions; to forecast air quality (the model uses observed weather, not forecasts).

## 6. Security and licences

- The model files are pickled scikit-learn objects (`joblib`). Loading a pickle can run arbitrary code: load them only from a trusted copy of this repository, with the scikit-learn version recorded in `models/metadata.json`. `tests/test_ml.py` checks their sha256 and that they reproduce the reported test metrics.
- Models and results: CC BY 4.0. They are derived from İBB Open Data (İBB Open Data Licence v1.0), ERA5 via Open-Meteo (CC BY 4.0, Copernicus) and Nager.Date. Required attribution texts: [`DATA_LICENSE.md`](DATA_LICENSE.md). İBB does not endorse or support this work.

## 7. Calibration of the scenario interface (`twin/calibration.py`)

The interface's field model runs in **calibrated mode** by default. Two parts of it are taken from the Maslak data instead of the literature; everything else (emission factors, kernel, shelter, leaves) is unchanged. A switch in the interface ("Calibrated with İBB Maslak data") turns both off and returns to the literature parameters. Reproduce with:

```bash
uv run python -m twin.calibration
```

It writes `models/maslak_pm10_scenario.joblib`, `models/maslak_pm10_2025_hourly.csv`, `models/twin_calibration.json` (with the model's sha256) and [`results/twin_calibration/report.md`](results/twin_calibration/report.md) with its figure. The fitted values are copied, rounded, into `params.yaml` (`field.calibration.*`); `tests/test_calibration.py` checks that they agree.

### A. Data-driven background

`C_bg = C_bg,literature · (PM10 / PM10_ref)^γ`

- **PM10_ref = 29.5 µg/m³**, the measured Maslak mean of 2023–2024. γ = 1 is an **assumption** (`microplastics.background_pm10_exponent`): the regional microplastic background is taken to scale with the regional coarse-particle level. No paired PM10–microplastic measurements exist to fit it.
- **Where PM10 comes from:**
  - **A 2025 block** ("Load from 2025 data"): the measured Maslak block mean. 97.2% of the 4,392 dataset hours are measured; the remaining hours are filled by the scenario model below and labelled so in the interface.
  - **Sliders moved away from the block:** the scenario model's change is added to the measured value, `PM10_block + model(sliders) − model(block)` (floored at 1 µg/m³), so the anchor stays the measurement. A ratio was rejected: where the model is near zero at the block, it inflates small changes without bound. Any slider away from the block's value is labelled "adjusted".
  - **Manual scenario** (no 2025 block): the scenario model's estimate.
- **Scenario PM10 model:** cubic splines of each slider meteorology feature (wind speed and direction, radiation, cloud cover, precipitation, humidity, temperature, dry days, stability) and ridge regression. A tree model was rejected because its response is piecewise constant, so the background would move in steps as a slider moves; `tests/test_calibration.py` checks that the chosen model has no steps. Knots and ridge strength are chosen by cross-validation inside 2023 with whole months as folds (chosen: 6 knots, alpha 100; CV R² 0.300).

| Model, test year 2024 | R² | RMSE (µg/m³) | MAE (µg/m³) |
|---|---|---|---|
| Climatology | −0.146 | 26.89 | 18.81 |
| Scenario model (splines + ridge, slider meteorology only) | 0.213 | 22.29 | 14.47 |
| Full gradient boosting (§2) | 0.142 | 23.26 | 14.06 |

On the measured 2025 hours, an independent year, the scenario model reaches only R² 0.085 (RMSE 17.83 µg/m³, n 5,834). This is why measured values are used wherever they exist and the model only fills gaps and gives the direction of a slider change.

In calibrated mode the background has no separate rain-washout or temperature term: the measured PM10 already contains both, and the scenario model's precipitation and temperature features give the response to those sliders.

The 2025 point dataset uses the same hourly series (column `f_bg_pm10` in `microplastics`, block mean 0.93, range 0.09–3.85), so the dataset and the interface share one background ([`DATA_CARD.md`](DATA_CARD.md) §4).

### B. Stability sensitivity

`index_used = D + s · (index − D)` on the fractional Pasquill index (A = 0 … F = 5, D = 3).

- s = 1 is the literature (Briggs urban σ unchanged); s < 1 moves every class towards neutral.
- **Fit:** the field model's local response at the station, averaged over the observed wind directions, is matched to the NO2 partial-dependence curve on stability, allowing a non-local share β that does not respond: `data ≈ (1 − β) · field(s) + β`. Fitted on 2023 (model trained on 2023), checked on 2024 (model trained on 2024). The calm-wind limit (1 m/s) is not identifiable from these data and stays at the literature value.

| | s | β | RMSE, fit year 2023 | RMSE, validation year 2024 |
|---|---|---|---|---|
| Literature (s fixed at 1, β fitted) | 1.00 | 0.45 | 0.076 | 0.131 |
| Calibrated | **0.37** | 0.37 | 0.064 | **0.099** |
| Fitted on 2024 alone (for comparison only) | 0.14 | 0.04 | — | — |

Both years give s well below 1, so the stability effect in the data is weaker than the literature σ. The two years disagree on the size (0.37 vs 0.14); the interface uses the 2023 fit, which is the more conservative change from the literature. Figure: [`results/twin_calibration/calibration.png`](results/twin_calibration/calibration.png).

### Limitations

- **PM10 is not microplastics.** Only its relative level is used. γ = 1 is untested; dust-transport episodes (Saharan dust raises PM10 strongly in some spring hours) will raise the modelled microplastic background although they carry little plastic.
- **s comes from NO2**, a gas emitted by traffic around a background station, not from coarse particles at the campus roadside. It is applied to all local sources in the field model.
- The scenario model explains about a fifth of the hourly PM10 variance at best; it is weak on 2025. It is not a forecast.
- The calibration does not change the source magnitudes; the field model's level at the roadside gates is still the uncalibrated part (the 2–3× difference from the point model, [`PARAMETERS.md`](PARAMETERS.md) §5). Only on-campus microplastic measurements can calibrate it.

