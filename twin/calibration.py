"""Twin calibration with real İBB Maslak data.

A. Background. A scenario PM10 model (splines + ridge on the slider meteorology only, calibration.scenario_features)
   is trained on 2023 and tested on 2024 and on the measured 2025 hours. It fills the gaps of the measured 2025
   hourly PM10 series for the dataset period and gives the background's response to slider changes.
   PM10_ref is the mean measured PM10 over calibration.pm10_ref_years.
B. Stability sensitivity s. The field model's local response at the station, averaged over the observed wind
   directions, is fitted to the NO2 partial dependence on wind (class D) and stability (3 m/s): data curve ≈
   (1 − β)·field(index_eff = D + s·(index − D)) + β. Fit on calibration.stability_fit.fit_year, validated on
   validate_year (each year's curves from a model trained on that year).

Usage: uv run python -m twin.calibration
Writes models/maslak_pm10_scenario.joblib, models/maslak_pm10_2025_hourly.csv, models/twin_calibration.json and
results/twin_calibration/. The fitted values are copied into params.yaml (field.calibration); tests/test_calibration.py
checks that they match the JSON.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json

import joblib
import numpy as np
import pandas as pd
import sklearn
from scipy.optimize import least_squares
from sklearn.linear_model import Ridge
from sklearn.model_selection import GroupKFold, cross_val_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import SplineTransformer

from twin import background, field, ml, ml_data, ml_plots, params
from twin.params import ROOT

RESULTS = ROOT / "results" / "twin_calibration"
TARGET_PM10 = "PM10"
PERCENT = 100
SENSITIVITY_DIGITS, PM10_REF_DIGITS, SERIES_DIGITS = 2, 1, 3   # rounding of the values copied to params.yaml / CSV


def features() -> list[str]:
    return params.get("calibration.scenario_features")


def scenario_model(n_knots: int, alpha: float) -> Pipeline:
    cfg = params.get("calibration.background_model")
    return make_pipeline(SplineTransformer(n_knots=n_knots, degree=cfg["degree"], knots="quantile",
                                           extrapolation="constant"), Ridge(alpha=alpha))


def select_background(train: pd.DataFrame) -> dict:
    """Cross-validation inside the training year with whole months as folds; returns the grid and the choice."""
    cfg = params.get("calibration.background_model")
    X, y, groups = train[features()], train[TARGET_PM10], train.index.month
    grid = {}
    for k in cfg["n_knots"]:
        for a in cfg["alphas"]:
            cv = cross_val_score(scenario_model(k, a), X, y, groups=groups, cv=GroupKFold(cfg["cv_folds"]), scoring="r2")
            grid[f"n_knots={k}, alpha={a:g}"] = {"n_knots": k, "alpha": a, "cv_r2": float(cv.mean())}
    best = max(grid.values(), key=lambda g: g["cv_r2"])
    return {"grid": grid, "chosen": best}


# --- A: background --------------------------------------------------------------------------------
def fit_background(table: pd.DataFrame) -> tuple[Pipeline, dict, dict]:
    train, test = ml.split(table, TARGET_PM10)
    sel = select_background(train)
    model = scenario_model(sel["chosen"]["n_knots"], sel["chosen"]["alpha"]).fit(train[features()], train[TARGET_PM10])
    clim = ml.Climatology().fit(train, train[TARGET_PM10])
    full = ml.gbm_model().fit(train[ml.FEATURES], train[TARGET_PM10])
    return model, {
        "scenario_model": ml.metrics(test[TARGET_PM10], model.predict(test[features()])),
        "climatology": ml.metrics(test[TARGET_PM10], clim.predict(test)),
        "full_gradient_boosting": ml.metrics(test[TARGET_PM10], full.predict(test[ml.FEATURES])),
    }, sel


def series_2025(model) -> pd.DataFrame:
    start, end = ml_data.span_2025()
    idx = pd.date_range(start, end + pd.Timedelta(days=1), freq="h", inclusive="left", name="time")
    X = ml.meteo_features(ml_data.load_era5(ml_data.ERA5_2025), idx)[features()]
    out = pd.DataFrame(index=idx)
    out["pm10_measured"] = ml_data.load_aq(ml_data.AQ_2025)[TARGET_PM10].reindex(idx)
    out["pm10_model"] = model.predict(X)
    out["pm10_used"] = out["pm10_measured"].fillna(out["pm10_model"])
    return out


def dataset_hours(idx: pd.DatetimeIndex) -> np.ndarray:
    mask = np.zeros(len(idx), bool)
    for p in params.get("meta.periods"):
        mask |= (idx >= pd.Timestamp(p["start"])) & (idx < pd.Timestamp(p["end"]) + pd.Timedelta(days=1))
    return mask


# --- B: stability sensitivity ---------------------------------------------------------------------
def field_responses() -> dict:
    """Local field response at the station for every direction bin: wind curve at class D, stability curve at the
    reference wind; literature physics (calibrated=False) at a fractional class given explicitly."""
    st = params.get("ml.station")
    model = field.Model()
    model.set_points(pd.DataFrame([{"id": 0, "name": st["name"], "lat": st["lat"], "lon": st["lon"]}]))
    base = dataclasses.replace(field.fallback_scenario(), calibrated=False)
    dirs, _ = ml.direction_weights()
    neutral = float(field.STABILITY.index(field.NEUTRAL))
    ref_u = params.get("ml.response_ref_wind_ms")
    wind, stab = ml._grid("ml.pd_wind_grid"), ml._grid("calibration.pd_stability_grid")

    def local(u: float, d: float, index: float) -> float:
        p = model.evaluate(dataclasses.replace(base, wind_ms=float(u), wind_dir_deg=float(d)), index=index).points.iloc[0]
        return float(p["mp_true"] - p[field.BACKGROUND])

    return {"dirs": dirs, "wind_grid": wind, "stability_grid": stab,
            "wind": np.array([[local(u, d, neutral) for u in wind] for d in dirs]),
            "stability": np.array([[local(ref_u, d, i) for i in stab] for d in dirs])}


def no2_curves(table: pd.DataFrame, year: int) -> dict:
    """NO2 partial dependence on wind and stability from a model trained on `year`, averaged over that year."""
    target = params.get("calibration.stability_fit")["target"]
    d = table[table[target].notna() & (table.index.year == year)]
    m = ml.gbm_model().fit(d[ml.FEATURES], d[target])
    wind, stab = ml._grid("ml.pd_wind_grid"), ml._grid("ml.pd_stability_grid")
    return {"wind_grid": wind, "wind": ml.pd_curve(m, d[ml.FEATURES], ml.WIND, wind),
            "stability_grid": stab, "stability": ml.pd_curve(m, d[ml.FEATURES], ml.STABILITY, stab)}


def model_curves(theta, resp: dict, weights: np.ndarray, data: dict) -> tuple[np.ndarray, np.ndarray]:
    """Field-model curves on the data grids for sensitivity s and non-local share β, normalised at the reference."""
    s, beta = theta
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    lw = weights @ resp["wind"]
    w = np.interp(data["wind_grid"], resp["wind_grid"], lw) / np.interp(ref_u, resp["wind_grid"], lw)
    ls = weights @ resp["stability"]
    eff = np.clip(ref_s + s * (data["stability_grid"] - ref_s), 0, len(field.STABILITY) - 1)
    st = np.interp(eff, resp["stability_grid"], ls) / np.interp(ref_s, resp["stability_grid"], ls)
    return (1 - beta) * w + beta, (1 - beta) * st + beta


def residuals(theta, resp, weights, data) -> np.ndarray:
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    w, s = model_curves(theta, resp, weights, data)
    dw = ml_plots.normalised(data["wind"], data["wind_grid"], ref_u)
    ds = ml_plots.normalised(data["stability"], data["stability_grid"], ref_s)
    return np.r_[w - dw, s - ds]


def _rmse(r: np.ndarray) -> float:
    return float(np.sqrt(np.mean(r ** 2)))


def fit_stability(table: pd.DataFrame, resp: dict) -> dict:
    cfg = params.get("calibration.stability_fit")
    years = {"fit": cfg["fit_year"], "validate": cfg["validate_year"]}
    data = {k: no2_curves(table, y) for k, y in years.items()}
    wts = {k: ml.direction_weights(y)[1] for k, y in years.items()}
    lo, hi = [cfg["sensitivity_bounds"][0], cfg["nonlocal_bounds"][0]], [cfg["sensitivity_bounds"][1], cfg["nonlocal_bounds"][1]]

    def fit(key: str, free_s: bool) -> np.ndarray:
        if free_s:
            r = least_squares(residuals, [cfg["sensitivity_start"], cfg["nonlocal_start"]], bounds=(lo, hi),
                              args=(resp, wts[key], data[key]))
            return r.x
        r = least_squares(lambda b: residuals([1.0, b[0]], resp, wts[key], data[key]), [cfg["nonlocal_start"]],
                          bounds=([lo[1]], [hi[1]]))
        return np.array([1.0, r.x[0]])

    cal, lit = fit("fit", True), fit("fit", False)
    alt = fit("validate", True)
    rm = {k: {"literature": _rmse(residuals(lit, resp, wts[k], data[k])),
              "calibrated": _rmse(residuals(cal, resp, wts[k], data[k]))} for k in years}
    curves = {k: {"data": {g: np.asarray(v).tolist() for g, v in data[k].items()},
                  "literature": [c.tolist() for c in model_curves(lit, resp, wts[k], data[k])],
                  "calibrated": [c.tolist() for c in model_curves(cal, resp, wts[k], data[k])]} for k in years}
    return {"years": years, "sensitivity": float(cal[0]), "nonlocal_share": float(cal[1]),
            "nonlocal_share_literature": float(lit[1]), "rmse": rm,
            "validate_year_alone": {"sensitivity": float(alt[0]), "nonlocal_share": float(alt[1])},
            "curves": curves}


# --- outputs --------------------------------------------------------------------------------------
def _report(cal: dict) -> str:
    bg, st = cal["background"], cal["stability"]
    y = params.get("ml.test_year")
    sel = cal["scenario_model"]["selection"]["chosen"]
    rows = [("climatology", bg["test"]["climatology"]),
            ("scenario model (splines + ridge, slider meteorology only)", bg["test"]["scenario_model"]),
            ("full gradient boosting (twin.ml)", bg["test"]["full_gradient_boosting"])]
    s25 = bg["series_2025"]
    lines = ["# Twin calibration with İBB Maslak data", "",
             "Generated by `uv run python -m twin.calibration`; see [`MODEL_CARD.md`](../../MODEL_CARD.md) §7.", "",
             "## A. Data-driven background", "",
             f"Scenario PM10 model, trained on {params.get('ml.train_year')}, test year {y}. Chosen by month-fold "
             f"cross-validation inside the training year: {sel['n_knots']} knots, ridge alpha {sel['alpha']:g} "
             f"(CV R² {sel['cv_r2']:.3f}).", "",
             "| Model | R² | RMSE (µg/m³) | MAE (µg/m³) | n |", "|---|---|---|---|---|"]
    lines += [f"| {n} | {m['r2']:.3f} | {m['rmse']:.2f} | {m['mae']:.2f} | {m['n']} |" for n, m in rows]
    m25 = s25["model_vs_measured"]
    lines += ["", f"Measured 2025 hours (independent year): R² {m25['r2']:.3f}, RMSE {m25['rmse']:.2f} µg/m³, n {m25['n']}.", "",
              f"2025 dataset period: {s25['dataset_hours']} hours, {s25['measured_share'] * PERCENT:.1f}% measured, "
              f"the rest filled by the scenario model. Mean PM10 {s25['mean_used']:.1f} µg/m³.", "",
              f"PM10_ref = {bg['pm10_ref']:.2f} µg/m³ (mean measured PM10, {'–'.join(map(str, bg['pm10_ref_years']))}).", "",
              "## B. Stability sensitivity", "",
              f"Fit year {st['years']['fit']}, validation year {st['years']['validate']}, target NO2. "
              "Data curve ≈ (1 − β)·field local response + β, field class index_eff = D + s·(index − D).", "",
              "| Parameter set | s | β | RMSE fit year | RMSE validation year |", "|---|---|---|---|---|",
              f"| literature | 1.00 | {st['nonlocal_share_literature']:.2f} | {st['rmse']['fit']['literature']:.3f} | "
              f"{st['rmse']['validate']['literature']:.3f} |",
              f"| calibrated | {st['sensitivity']:.2f} | {st['nonlocal_share']:.2f} | {st['rmse']['fit']['calibrated']:.3f} | "
              f"{st['rmse']['validate']['calibrated']:.3f} |", "",
              f"Fitted on the validation year alone: s = {st['validate_year_alone']['sensitivity']:.2f}, "
              f"β = {st['validate_year_alone']['nonlocal_share']:.2f}.", "",
              "Figure: `calibration.png` (validation year).", ""]
    return "\n".join(lines)


def run() -> dict:
    ml_data.main()
    background.MODELS.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    table = ml.build_table()
    model, test, sel = fit_background(table)
    joblib.dump(model, background.SCENARIO_MODEL)
    s = series_2025(model)
    s.round(SERIES_DIGITS).to_csv(background.SERIES_2025, date_format="%Y-%m-%dT%H:%M:%S", lineterminator="\n")
    measured = s["pm10_measured"].notna()
    in_ds = dataset_hours(s.index)
    years = params.get("calibration.pm10_ref_years")
    ref = float(table.loc[table.index.year.isin(years), TARGET_PM10].mean())
    resp = field_responses()
    st = fit_stability(table, resp)
    cal = {
        "background": {
            "pm10_ref": ref, "pm10_ref_rounded": round(ref, PM10_REF_DIGITS), "pm10_ref_years": years, "test": test,
            "series_2025": {"file": background.SERIES_2025.name, "dataset_hours": int(in_ds.sum()),
                            "measured_share": float(measured[in_ds].mean()), "mean_used": float(s.loc[in_ds, "pm10_used"].mean()),
                            "model_vs_measured": ml.metrics(s.loc[measured, "pm10_measured"], s.loc[measured, "pm10_model"])}},
        "scenario_model": {"file": background.SCENARIO_MODEL.name, "sha256": hashlib.sha256(background.SCENARIO_MODEL.read_bytes()).hexdigest(),
                           "features": features(), "train_year": params.get("ml.train_year"), "selection": sel,
                           "sklearn_version": sklearn.__version__,
                           "warning": "Pickled scikit-learn model: load only from a trusted source, with the same scikit-learn version."},
        "stability": {**st, "sensitivity_rounded": round(st["sensitivity"], SENSITIVITY_DIGITS),
                      "direction_bins_deg": resp["dirs"].tolist()},
    }
    background.CALIBRATION.write_text(json.dumps(cal, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (RESULTS / "report.md").write_text(_report(cal), encoding="utf-8")
    ml_plots.calibration(cal["stability"]["curves"]["validate"], st["years"]["validate"], RESULTS)
    print(f"PM10 scenario model test R² {test['scenario_model']['r2']:.3f}; PM10_ref {ref:.2f}; "
          f"stability sensitivity {st['sensitivity']:.3f} (β {st['nonlocal_share']:.2f}); RMSE validation "
          f"{st['rmse']['validate']['literature']:.3f} → {st['rmse']['validate']['calibrated']:.3f}")
    return cal


if __name__ == "__main__":
    run()
