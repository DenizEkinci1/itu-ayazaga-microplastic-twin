"""Data-driven model of hourly PM10 (primary) and NO2 (traffic check) at the İBB Maslak station.

Trained on 2023, tested on 2024. Baselines: climatology (month × day type × hour mean of 2023) and a ridge
regression; main model: histogram gradient boosting. No lagged pollutant values are used as features.
PM10 is a proxy for coarse airborne particles near the campus; it is NOT a microplastic measurement.

Usage: uv run python -m twin.ml
Writes models/ (trained models + metadata) and results/maslak_model/ (metrics, report, figures).
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import partial_dependence, permutation_importance
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline, make_pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from twin import field, ml_data, ml_plots, params
from twin.params import ROOT

MODELS = ROOT / "models"
RESULTS = ROOT / "results" / "maslak_model"
METADATA = MODELS / "metadata.json"

ERA5_FEATURES = ["temperature_2m", "relative_humidity_2m", "precipitation", "wind_speed_10m",
                 "boundary_layer_height", "shortwave_radiation", "cloud_cover"]
DERIVED_FEATURES = ["wind_dir_sin", "wind_dir_cos", "stability_index", "dry_days"]
TRAFFIC_FEATURES = ["traffic_vehicles", "traffic_speed"]
CALENDAR_NUMERIC = ["is_public_holiday"]
CATEGORICAL = ["hour", "weekday", "academic_term"]
NUMERIC = ERA5_FEATURES + DERIVED_FEATURES + TRAFFIC_FEATURES + CALENDAR_NUMERIC
FEATURES = NUMERIC + CATEGORICAL
TERMS = ("lecture", "exam", "term_break", "summer")
WIND, STABILITY, BLH = "wind_speed_10m", "stability_index", "boundary_layer_height"
DAY_TYPES = ("weekday", "saturday", "sunday_or_holiday")
SATURDAY, SUNDAY = 5, 6
HOURS_PER_DAY = field.HOURS_PER_DAY
REPORT_WIND_MS = (1.0, 6.0, 9.0)
FULL_TURN_DEG = 360.0
WEIGHT_DIGITS = 6          # direction weights stored in metrics.json
SHOW, DIGITS = 3, 3          # console/error output only
MODEL_NAMES = ("climatology", "linear", "gradient_boosting")


# --- features ---------------------------------------------------------------------------------------------
def _dry_days(precip: pd.Series) -> pd.Series:
    """Days since the last measurable-rain hour strictly before each hour (AP-42 threshold), capped like the
    field model's dry-days slider. Uses only past values."""
    cap = float(params.get("field.sliders")["dry_days"][1])
    wet = precip >= params.get("field.resuspension.wet_threshold_mm")
    last_wet = pd.Series(precip.index.where(wet), index=precip.index).ffill().shift(1)
    days = (precip.index.to_series() - last_wet).dt.total_seconds() / field.S_PER_H / HOURS_PER_DAY
    return days.fillna(cap).clip(upper=cap)


def _academic_term(dates: pd.DatetimeIndex) -> pd.Series:
    out = pd.Series(np.nan, index=dates, dtype="object")
    for t in params.get("ml.academic_terms"):
        out[(dates >= pd.Timestamp(t["start"])) & (dates <= pd.Timestamp(t["end"]) + pd.Timedelta(days=1)
                                                    - pd.Timedelta(hours=1))] = t["term"]
    if out.isna().any():
        raise ValueError(f"hours without an academic term: {list(out.index[out.isna()][:SHOW])}")
    return out


def traffic_cell(tr: pd.DataFrame) -> str:
    """First cell in ml.traffic_cell_order (nearest to the station) whose hourly coverage reaches
    ml.traffic_min_coverage in every year. The station's own cell has no İBB records."""
    need = params.get("ml.traffic_min_coverage")
    for cell in params.get("ml.traffic_cell_order"):
        col = f"{cell}_vehicles"
        if col in tr and (tr[col].notna().groupby(tr.index.year).mean() >= need).all():
            return cell
    raise ValueError("no traffic cell near the station has enough hourly records")


def meteo_features(full: pd.DataFrame, idx: pd.DatetimeIndex) -> pd.DataFrame:
    """ERA5 and derived meteorological features on the hours idx; full may start earlier (dry-days spin-up)."""
    era = full.reindex(idx)
    df = era[ERA5_FEATURES].copy()
    rad = np.radians(era["wind_direction_10m"])
    df["wind_dir_sin"], df["wind_dir_cos"] = np.sin(rad), np.cos(rad)
    df["stability_index"] = [field.auto_stability_index(w, s, c) for w, s, c in
                             zip(era["wind_speed_10m"], era["shortwave_radiation"], era["cloud_cover"])]
    df["dry_days"] = _dry_days(full["precipitation"]).reindex(idx)      # spin-up rows before the first hour
    return df


def build_table() -> pd.DataFrame:
    """One row per local hour 2023-01-01 00:00 … 2024-12-31 23:00 with features and targets (NaN if missing)."""
    start, end = (pd.Timestamp(params.get(k)) for k in ("ml.start", "ml.end"))
    idx = pd.date_range(start, end + pd.Timedelta(days=1), freq="h", inclusive="left", name="time")
    df = meteo_features(ml_data.load_era5(), idx)
    tr = ml_data.load_traffic().reindex(idx)
    cell = traffic_cell(tr)
    df["traffic_vehicles"], df["traffic_speed"] = tr[f"{cell}_vehicles"], tr[f"{cell}_speed"]
    df.attrs["traffic_cell"] = cell
    hol = set(ml_data.load_holidays()["date"].dt.normalize())
    days = idx.normalize()
    df["is_public_holiday"] = days.isin(hol).astype(float)
    df["hour"] = idx.hour
    df["weekday"] = idx.weekday
    df["academic_term"] = _academic_term(idx).map({t: i for i, t in enumerate(TERMS)}).astype(int)
    aq = ml_data.load_aq().reindex(idx)
    for t in params.get("ml.targets"):
        df[t] = aq[t]
    return df


def split(df: pd.DataFrame, target: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = df[df[target].notna()]
    years = d.index.year
    return d[years == params.get("ml.train_year")], d[years == params.get("ml.test_year")]


# --- models -----------------------------------------------------------------------------------------------
def _day_type(df: pd.DataFrame) -> np.ndarray:
    return np.select([(df["weekday"] == SUNDAY) | (df["is_public_holiday"] > 0), df["weekday"] == SATURDAY],
                     [DAY_TYPES[2], DAY_TYPES[1]], DAY_TYPES[0])


class Climatology:
    """Mean of the training year by month × day type × hour; falls back to the hour mean."""

    def fit(self, X: pd.DataFrame, y: pd.Series) -> "Climatology":
        k = pd.DataFrame({"m": X.index.month, "d": _day_type(X), "h": X["hour"].to_numpy(), "y": y.to_numpy()})
        self.table_ = k.groupby(["m", "d", "h"])["y"].mean()
        self.hour_ = k.groupby("h")["y"].mean()
        return self

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        keys = pd.MultiIndex.from_arrays([X.index.month, _day_type(X), X["hour"].to_numpy()])
        out = self.table_.reindex(keys).to_numpy()
        return np.where(np.isnan(out), self.hour_.reindex(X["hour"]).to_numpy(), out)


def linear_model() -> Pipeline:
    pre = ColumnTransformer([
        ("num", make_pipeline(SimpleImputer(strategy="median", add_indicator=True), StandardScaler()), NUMERIC),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    return Pipeline([("pre", pre), ("ridge", Ridge(alpha=params.get("ml.ridge_alpha")))])


def gbm_model() -> HistGradientBoostingRegressor:
    return HistGradientBoostingRegressor(categorical_features=CATEGORICAL, **params.get("ml.gbm"))


def sensitivity_no_blh(train: pd.DataFrame, test: pd.DataFrame, target: str) -> dict:
    """Same gradient-boosting set-up without boundary_layer_height, which is missing for Jan–Jun 2024 in the
    ERA5 archive used here. Reported next to the main model; it does not replace it."""
    feats = [f for f in FEATURES if f != BLH]
    m = gbm_model().fit(train[feats], train[target])
    return metrics(test[target], m.predict(test[feats]))


def fit_all(train: pd.DataFrame, target: str) -> dict:
    X, y = train[FEATURES], train[target]
    return {"climatology": Climatology().fit(X, y), "linear": linear_model().fit(X, y),
            "gradient_boosting": gbm_model().fit(X, y)}


def metrics(y: pd.Series, pred: np.ndarray) -> dict:
    return {"r2": float(r2_score(y, pred)), "rmse": float(np.sqrt(mean_squared_error(y, pred))),
            "mae": float(mean_absolute_error(y, pred)), "n": int(len(y))}


# --- interpretation and physical comparison ---------------------------------------------------------------
def _grid(key: str) -> np.ndarray:
    lo, hi, n = params.get(key)
    return np.linspace(lo, hi, int(n))


def pd_curve(model, X: pd.DataFrame, feature: str, grid: np.ndarray) -> np.ndarray:
    n = min(params.get("ml.pd_sample"), len(X))
    Xs = X.sample(n=n, random_state=params.get("ml.random_state"))
    res = partial_dependence(model, Xs, [feature], custom_values={feature: grid}, method="brute", kind="average")
    return np.asarray(res["average"][0], float)


def direction_weights(year: int | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Bin centres (deg, meteorological 'from') and frequencies of the observed test-year ERA5 wind direction.
    All test-year hours are used; the partial-dependence sample uses test hours with a target value, a
    negligible difference in the direction distribution."""
    n = params.get("ml.phys_direction_bins")
    era = ml_data.load_era5()
    year = params.get("ml.test_year") if year is None else year
    d = era.loc[era.index.year == year, "wind_direction_10m"].to_numpy() % FULL_TURN_DEG
    width = FULL_TURN_DEG / n
    counts = np.bincount(np.floor(d / width).astype(int) % n, minlength=n)
    return (np.arange(n) + 1 / 2) * width, counts / counts.sum()


def physical_response() -> dict:
    """Field-model response at the Maslak station location. Base: the mid-range slider scenario built from
    params.yaml only (reproducible from a fresh clone; the 2025 outputs are not needed). Wind is varied at the
    reference stability, stability at the reference wind, so neither curve mixes in the other variable. Each
    value is the average over wind directions weighted by the observed test-year direction frequency, like the
    data model's partial dependence, which averages over the observed directions."""
    ref_u = params.get("ml.response_ref_wind_ms")
    ref_class = field.STABILITY[int(params.get("ml.response_ref_stability"))]
    base = dataclasses.replace(field.fallback_scenario(), label="mid-range sliders (params.yaml)",
                               calibrated=False)          # literature physics: the model being checked
    st = params.get("ml.station")
    model = field.Model()
    model.set_points(pd.DataFrame([{"id": 0, "name": st["name"], "lat": st["lat"], "lon": st["lon"]}]))

    dirs, weights = direction_weights()

    def by_dir(**kw) -> np.ndarray:
        """(total, local) for every direction bin, shape (n_bins, 2)."""
        out = []
        for d in dirs:
            p = model.evaluate(dataclasses.replace(base, wind_dir_deg=float(d), **kw)).points.iloc[0]
            out.append((float(p["mp_true"]), float(p["mp_true"] - p[field.BACKGROUND])))
        return np.array(out)

    wind = _grid("ml.pd_wind_grid")
    letters = list(field.STABILITY)
    w_all = np.array([by_dir(wind_ms=float(u), stability=ref_class) for u in wind])       # (wind, dir, 2)
    s_all = np.array([by_dir(stability=c, wind_ms=ref_u) for c in letters])               # (class, dir, 2)
    w, s = np.tensordot(w_all, weights, axes=(1, 0)), np.tensordot(s_all, weights, axes=(1, 0))
    fa_local_by_dir = s_all[-1, :, 1] / s_all[0, :, 1]
    return {"scenario": base.label, "wind_curve_stability": ref_class, "stability_curve_wind_ms": ref_u,
            "direction_bins_deg": dirs.tolist(), "direction_weights": weights.round(WEIGHT_DIGITS).tolist(),
            "local_f_over_a_by_direction": {"min": float(fa_local_by_dir.min()), "max": float(fa_local_by_dir.max())}, "wind_grid": wind.tolist(), "wind_total": w[:, 0].tolist(),
            "wind_local": w[:, 1].tolist(), "stability_grid": list(range(len(letters))),
            "stability_total": s[:, 0].tolist(), "stability_local": s[:, 1].tolist()}


# --- outputs ----------------------------------------------------------------------------------------------
def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _report(res: dict, phys: dict) -> str:
    lines = ["# Maslak PM10 / NO2 model — results", "",
             f"Train {params.get('ml.train_year')}, test {params.get('ml.test_year')} (hourly, İBB Maslak station). "
             "Generated by `uv run python -m twin.ml`; see [`MODEL_CARD.md`](../../MODEL_CARD.md).", "",
             "## Test-set metrics (2024)", "",
             "| Target | Model | R² | RMSE (µg/m³) | MAE (µg/m³) | n |", "|---|---|---|---|---|---|"]
    for target, r in res.items():
        for name in MODEL_NAMES:
            m = r["test"][name]
            lines.append(f"| {target} | {name.replace('_', ' ')} | {m['r2']:.3f} | {m['rmse']:.2f} | "
                         f"{m['mae']:.2f} | {m['n']} |")
    lines += ["", "**Sensitivity (not the main model):** boundary_layer_height is missing for Jan–Jun 2024 in the "
              "ERA5 archive used here; the same gradient-boosting set-up without it gives:", ""]
    for target, r in res.items():
        m = r["sensitivity_gradient_boosting_without_blh"]
        lines.append(f"- {target}: R² {m['r2']:.3f}, RMSE {m['rmse']:.2f}, MAE {m['mae']:.2f} "
                     f"({r['test_blh_missing_hours']} of {m['n']} test hours without boundary-layer height)")
    lines += ["", "## Permutation importance of the gradient-boosting model (2024, drop in R²)", ""]
    for target, r in res.items():
        top = sorted(r["importance"]["mean"].items(), key=lambda kv: -kv[1])
        lines.append(f"- **{target}:** " + ", ".join(f"{k} {v:.3f}" for k, v in top))
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    lines += ["", "## Wind and stability response: data model vs physical field model", "",
              f"Ratios relative to the reference (wind {ref_u} m/s, stability {phys['wind_curve_stability']}). "
              f"Physical model: field model at the Maslak station location, scenario {phys['scenario']}; wind "
              f"varied at stability {phys['wind_curve_stability']}, stability varied at "
              f"{phys['stability_curve_wind_ms']} m/s, each averaged over wind direction weighted by the observed "
              f"{params.get('ml.test_year')} ERA5 direction frequency ({len(phys['direction_bins_deg'])} bins). "
              "Data model: partial dependence, other features (including wind direction) at their observed "
              f"{params.get('ml.test_year')} values. Field-model local F/A for single directions ranges from "
              f"{phys['local_f_over_a_by_direction']['min']:.2f} to {phys['local_f_over_a_by_direction']['max']:.2f}.", "",
              "| Curve | wind 1 m/s | wind 6 m/s | wind 9 m/s | stability A | stability F | F/A |",
              "|---|---|---|---|---|---|---|"]
    wind_pts, stab_pts = REPORT_WIND_MS, (0, len(field.STABILITY) - 1)

    def row(label, wg, wc, sg, sc):
        wn, sn = ml_plots.normalised(np.asarray(wc), np.asarray(wg), ref_u), ml_plots.normalised(np.asarray(sc), np.asarray(sg, float), ref_s)
        vals = [np.interp(u, wg, wn) for u in wind_pts] + [np.interp(s, sg, sn) for s in stab_pts]
        vals.append(vals[-1] / vals[-2])
        return f"| {label} | " + " | ".join(f"{v:.2f}" for v in vals) + " |"

    for target, r in res.items():
        c = r["curves"]
        lines.append(row(f"{target}, gradient boosting", c["wind_grid"], c["wind_pd"], c["stability_grid"],
                         c["stability_pd"]))
    lines.append(row("Field model, local sources", phys["wind_grid"], phys["wind_local"], phys["stability_grid"],
                     phys["stability_local"]))
    lines.append(row("Field model, incl. background", phys["wind_grid"], phys["wind_total"],
                     phys["stability_grid"], phys["stability_total"]))
    lines += ["", "Figures: `response_wind_stability.png`, `permutation_importance.png`, `test_2024_daily.png`.", ""]
    return "\n".join(lines)


def run() -> dict:
    ml_data.main()
    MODELS.mkdir(parents=True, exist_ok=True)
    RESULTS.mkdir(parents=True, exist_ok=True)
    table = build_table()
    res, preds, meta_models = {}, {}, {}
    for target in params.get("ml.targets"):
        train, test = split(table, target)
        fitted = fit_all(train, target)
        Xte, yte = test[FEATURES], test[target]
        p = {name: m.predict(Xte if name != "climatology" else test) for name, m in fitted.items()}
        gbm = fitted["gradient_boosting"]
        imp = permutation_importance(gbm, Xte, yte, n_repeats=params.get("ml.permutation_repeats"),
                                     random_state=params.get("ml.random_state"), scoring="r2")
        wind, stab = _grid("ml.pd_wind_grid"), _grid("ml.pd_stability_grid")
        res[target] = {
            "train": {name: metrics(train[target], m.predict(train[FEATURES] if name != "climatology" else train))
                      for name, m in fitted.items()},
            "test": {name: metrics(yte, v) for name, v in p.items()},
            "sensitivity_gradient_boosting_without_blh": sensitivity_no_blh(train, test, target),
            "test_blh_missing_hours": int(test[BLH].isna().sum()),
            "importance": {"mean": dict(zip(FEATURES, imp.importances_mean.round(5).tolist())),
                           "std": dict(zip(FEATURES, imp.importances_std.round(5).tolist()))},
            "curves": {"wind_grid": wind.tolist(), "wind_pd": pd_curve(gbm, Xte, WIND, wind).tolist(),
                       "stability_grid": stab.tolist(), "stability_pd": pd_curve(gbm, Xte, STABILITY, stab).tolist()},
            "coverage": {"train_hours": int(len(train)), "test_hours": int(len(test))},
        }
        preds[target] = pd.DataFrame({"observed": yte, **p}, index=test.index)
        path = MODELS / f"maslak_{target.lower()}_gradient_boosting.joblib"
        joblib.dump(gbm, path)
        meta_models[target] = {"file": path.name, "sha256": _sha256(path), "test_metrics": res[target]["test"]["gradient_boosting"]}
    phys = physical_response()
    (RESULTS / "metrics.json").write_text(json.dumps({"targets": res, "physical_response": phys}, indent=1) + "\n",
                                          encoding="utf-8")
    (RESULTS / "report.md").write_text(_report(res, phys), encoding="utf-8")
    ml_plots.responses({t: r["curves"] for t, r in res.items()}, phys, RESULTS)
    ml_plots.importance({t: r["importance"] for t, r in res.items()}, RESULTS)
    ml_plots.predictions(preds, MODEL_NAMES, RESULTS)
    meta = {"station": params.get("ml.station"), "features": FEATURES,
            "traffic_cell": {"name": table.attrs["traffic_cell"],
                             "geohash": params.get("ml.traffic_cells")[table.attrs["traffic_cell"]]}, "categorical_features": CATEGORICAL,
            "academic_term_codes": dict(enumerate(TERMS)), "train_year": params.get("ml.train_year"),
            "test_year": params.get("ml.test_year"), "gbm_params": params.get("ml.gbm"),
            "era5_grid_point": ml_data.era5_grid_point(),
            "sklearn_version": sklearn.__version__, "models": meta_models,
            "warning": "Pickled scikit-learn models: load only from a trusted source, with the same scikit-learn version."}
    METADATA.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for t, r in res.items():
        print(t, {k: round(v["r2"], DIGITS) for k, v in r["test"].items()})
    return res


if __name__ == "__main__":
    run()
