"""Twin calibration with İBB Maslak data: committed artefacts, params agreement, calibrated vs literature field model."""
import hashlib
import json
from dataclasses import replace

import numpy as np
import pandas as pd
import pytest

from twin import background, calibration, field, io, ml, ml_data, ml_plots, params

CAL = json.loads(background.CALIBRATION.read_text(encoding="utf-8"))
NEUTRAL = float(field.STABILITY.index(field.NEUTRAL))


@pytest.fixture(scope="module")
def model():
    return field.Model()


@pytest.fixture(scope="module")
def table():
    return ml.build_table()


@pytest.fixture(scope="module")
def tables():
    if not (io.OUT / "parquet" / "meteo_points.parquet").exists():
        pytest.skip("no 2025 outputs: run uv run python -m twin.build first")
    from twin import app
    return app.load_tables(io.OUT)


# --- committed artefacts and params.yaml ---------------------------------------------------------
def test_params_carry_the_fitted_values():
    st, bg = CAL["stability"], CAL["background"]
    assert params.get("field.calibration.stability_sensitivity") == round(st["sensitivity"], calibration.SENSITIVITY_DIGITS)
    assert params.get("field.calibration.background_pm10_ref_ug_m3") == round(bg["pm10_ref"], calibration.PM10_REF_DIGITS)


def test_pm10_ref_is_the_measured_mean(table):
    years = params.get("calibration.pm10_ref_years")
    assert CAL["background"]["pm10_ref"] == pytest.approx(table.loc[table.index.year.isin(years), "PM10"].mean())


def test_scenario_model_checksum_and_refit(table):
    assert hashlib.sha256(background.SCENARIO_MODEL.read_bytes()).hexdigest() == CAL["scenario_model"]["sha256"]
    model, test, sel = calibration.fit_background(table)
    assert sel == CAL["scenario_model"]["selection"]
    assert test == CAL["background"]["test"]
    _, t24 = ml.split(table, "PM10")
    np.testing.assert_allclose(model.predict(t24[calibration.features()]),
                               background._model().predict(t24[calibration.features()]), rtol=1e-12)


def test_scenario_model_beats_climatology_on_the_test_year():
    t = CAL["background"]["test"]
    assert t["scenario_model"]["r2"] > t["climatology"]["r2"] and t["scenario_model"]["rmse"] < t["climatology"]["rmse"]


def test_series_2025_is_measured_where_possible():
    s = pd.read_csv(background.SERIES_2025, parse_dates=["time"]).set_index("time")
    aq = ml_data.load_aq(ml_data.AQ_2025)["PM10"].reindex(s.index)
    has = aq.notna()
    np.testing.assert_allclose(s.loc[has, "pm10_used"], aq[has].round(calibration.SERIES_DIGITS))
    np.testing.assert_allclose(s.loc[~has, "pm10_used"], s.loc[~has, "pm10_model"])
    in_ds = calibration.dataset_hours(s.index)
    assert s.loc[in_ds, "pm10_used"].notna().all()
    assert CAL["background"]["series_2025"]["measured_share"] == pytest.approx(has[in_ds].mean())


def test_stored_stability_fit_reproduces_its_rmse():
    """The RMSEs in the JSON follow from the stored data and model curves (no stale or hand-edited numbers)."""
    ref_u, ref_s = params.get("ml.response_ref_wind_ms"), params.get("ml.response_ref_stability")
    for split, c in CAL["stability"]["curves"].items():
        d = c["data"]
        target = np.r_[ml_plots.normalised(np.array(d["wind"]), np.array(d["wind_grid"]), ref_u),
                       ml_plots.normalised(np.array(d["stability"]), np.array(d["stability_grid"]), ref_s)]
        for name in ("literature", "calibrated"):
            r = np.r_[np.array(c[name][0]), np.array(c[name][1])] - target
            assert np.sqrt(np.mean(r ** 2)) == pytest.approx(CAL["stability"]["rmse"][split][name], rel=1e-9)


def test_stability_calibration_improves_the_validation_year():
    rm = CAL["stability"]["rmse"]["validate"]
    assert rm["calibrated"] < rm["literature"]
    lo, hi = params.get("calibration.stability_fit")["sensitivity_bounds"]
    assert lo <= CAL["stability"]["sensitivity"] < 1 <= hi


def test_report_is_generated_from_the_calibration():
    assert calibration._report(CAL) == (calibration.RESULTS / "report.md").read_text(encoding="utf-8")


# --- field model: literature vs calibrated ------------------------------------------------------
def test_effective_index_moves_towards_neutral():
    s = params.get("field.calibration.stability_sensitivity")
    assert field.effective_index(NEUTRAL, True) == NEUTRAL
    assert field.effective_index(0.0, True) == pytest.approx(NEUTRAL * (1 - s))
    assert field.effective_index(0.0, False) == 0.0 and field.effective_index(5.0, False) == 5.0


def test_literature_mode_is_the_uncalibrated_model(model):
    scn = replace(field.fallback_scenario(), calibrated=False, precip_mm_h=0.0)
    r = model.evaluate(scn)
    assert r.background == pytest.approx(params.get("microplastics.background"))
    assert r.stability_index == pytest.approx(round(field.stability_index(scn), field.KEY_DIGITS_STAB))
    assert r.pm10 is None and r.pm10_source == background.SOURCE_LITERATURE


def test_calibrated_stability_effect_is_weaker(model):
    base = field.fallback_scenario()

    def ratio(cal):
        f, a = (model.evaluate(replace(base, stability=c, calibrated=cal)) for c in "FA")
        return (f.true - f.background)[model._campus].mean() / (a.true - a.background)[model._campus].mean()
    assert 1 < ratio(True) < ratio(False)


def test_block_background_uses_measured_pm10(model, tables):
    b = field.from_2025(params.get("field.default_block"), tables)
    ts = pd.Timestamp(params.get("field.default_block"))
    hours = pd.date_range(ts, periods=params.get("meta.block_hours"), freq="h")
    measured = ml_data.load_aq(ml_data.AQ_2025)["PM10"].reindex(hours)
    assert measured.notna().all()
    r = model.evaluate(b)
    assert r.pm10 == pytest.approx(measured.mean(), abs=1e-3) and r.pm10_source == background.SOURCE_MEASURED
    assert r.background == pytest.approx(params.get("microplastics.background") * background.factor(r.pm10))


def test_slider_change_adjusts_and_manual_uses_the_model(model, tables):
    b = field.from_2025(params.get("field.default_block"), tables)
    moved = replace(b, wind_ms=b.wind_ms + 3)
    windy = model.evaluate(moved)
    assert windy.pm10_source == background.SOURCE_ADJUSTED
    a = b.pm10_anchor
    assert windy.pm10 == pytest.approx(max(a.pm10 + background.predict_raw(field.pm10_features(moved)) - a.pred,
                                           background.PM10_FLOOR_UG_M3))
    manual = model.evaluate(field.fallback_scenario())
    assert manual.pm10_source == background.SOURCE_MODEL
    assert manual.pm10 == pytest.approx(background.predict(field.pm10_features(field.fallback_scenario())))


def low_model_block(tables) -> field.Scenario:
    """The 2025 block where the scenario model is lowest relative to the measurement (the hardest case for the anchor)."""
    rows = []
    for blk in field.block_starts(tables):
        s = field.from_2025(blk, tables)
        if s.pm10_anchor is not None:
            rows.append((s.pm10_anchor.pred - s.pm10_anchor.pm10, blk))
    return field.from_2025(min(rows)[1], tables)


def test_any_moved_slider_is_labelled_adjusted(model, tables):
    """Moving a slider is never shown as 'measured', even where the model is flat or floored."""
    b = low_model_block(tables)
    for k, dv in (("wind_ms", 2.0), ("wind_ms", -1.0), ("precip_mm_h", 1.0), ("cloud_pct", 10.0)):
        assert model.evaluate(replace(b, **{k: getattr(b, k) + dv})).pm10_source == background.SOURCE_ADJUSTED
    assert model.evaluate(b).pm10_source in (background.SOURCE_MEASURED, background.SOURCE_GAPFILLED)


@pytest.mark.parametrize("which", ["default", "low_model"])
def test_background_is_continuous_and_bounded_in_wind(tables, which):
    """No steps (< 0.5% per 0.01 m/s) and no blow-up: over the whole wind range the background stays within the
    range of measured 2025 PM10, also at the block where the model is far below the measurement."""
    b = field.from_2025(params.get("field.default_block"), tables) if which == "default" else low_model_block(tables)
    pm = []
    for u in np.arange(0.5, 10.0, 0.01):
        s = replace(b, wind_ms=float(u))
        pm.append(background.scenario_pm10(field.pm10_features(s), s.pm10_anchor)[0])
    bg = np.array([background.factor(v) for v in pm])
    assert np.abs(np.diff(bg) / bg[:-1]).max() < 0.005
    measured = ml_data.load_aq(ml_data.AQ_2025)["PM10"]
    assert max(pm) <= measured.max()


# --- 2025 point dataset ------------------------------------------------------------------------
def test_dataset_background_follows_measured_pm10(tables):
    mp = pd.read_parquet(io.OUT / "parquet" / "microplastics.parquet")
    s = pd.read_csv(background.SERIES_2025, parse_dates=["time"]).set_index("time")["pm10_used"]
    blocks = mp["block_start"].dt.tz_localize(None)
    hours = s.groupby(s.index.floor(f"{params.get('meta.block_hours')}h")).apply(
        lambda v: np.mean([background.factor(x) for x in v]))
    np.testing.assert_allclose(mp["f_bg_pm10"].to_numpy(), hours.reindex(blocks).to_numpy(), rtol=1e-9)


def test_series_and_weather_share_local_time():
    """The AQ series is naive local time; the ERA5 file must be in the same zone, or the hours would be shifted."""
    era5 = json.loads(ml_data.ERA5_2025.read_text(encoding="utf-8"))
    assert era5["timezone"] == params.get("meta.timezone")
    mp = pd.read_parquet(io.OUT / "parquet" / "microplastics.parquet")
    assert str(mp["block_start"].dt.tz) == params.get("meta.timezone")
