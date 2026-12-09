"""Phase 4 — Maslak PM10/NO2 model: no leakage, time split, determinism, baselines, committed artefacts."""
import hashlib
import json
import math

import joblib
import numpy as np
import pandas as pd
import pytest

from twin import ml, params

POLLUTANTS = set(params.get("ml.aq_pollutants"))


@pytest.fixture(scope="module")
def table():
    return ml.build_table()


def test_features_contain_no_pollutant_or_lag():
    assert not POLLUTANTS & set(ml.FEATURES)
    words = {w for f in ml.FEATURES for w in f.lower().split("_")}     # whole words: "co" must not match "cover"
    assert not {p.lower() for p in POLLUTANTS} & words
    assert not {"lag", "rolling", "prev", "previous"} & words


def test_features_do_not_depend_on_targets(table, monkeypatch):
    """Perturbing every pollutant value must leave the feature columns unchanged."""
    aq = ml.ml_data.load_aq()
    noisy = aq * 3.0 + 17.0
    monkeypatch.setattr(ml.ml_data, "load_aq", lambda: noisy)
    other = ml.build_table()
    pd.testing.assert_frame_equal(table[ml.FEATURES], other[ml.FEATURES])
    assert not table["PM10"].equals(other["PM10"])


def test_dry_days_use_only_the_past():
    idx = pd.date_range("2023-03-01", periods=240, freq="h")
    rain = pd.Series(0.0, index=idx)
    rain.iloc[[10, 100]] = 2.0
    base = ml._dry_days(rain)
    later = rain.copy()
    later.iloc[150:] = 5.0                           # change the future only
    assert base.iloc[:151].equals(ml._dry_days(later).iloc[:151])
    assert base.iloc[10] == params.get("field.sliders")["dry_days"][1]   # the rain hour itself is not "before"
    assert base.iloc[11] == pytest.approx(1 / 24)


def test_time_split(table):
    for target in params.get("ml.targets"):
        train, test = ml.split(table, target)
        assert set(train.index.year) == {params.get("ml.train_year")}
        assert set(test.index.year) == {params.get("ml.test_year")}
        assert train.index.max() < test.index.min()
        assert train[target].notna().all() and test[target].notna().all()


def test_feature_table_shape(table):
    assert len(table) == 2 * 8760 + 24                # 2023 + 2024 (leap year), hourly
    assert table[ml.FEATURES].drop(columns=["boundary_layer_height", "traffic_vehicles", "traffic_speed"]).notna().all().all()
    assert table["stability_index"].between(0, 5).all()
    assert set(table["academic_term"]) <= set(range(len(ml.TERMS)))
    assert table.attrs["traffic_cell"] in params.get("ml.traffic_cell_order")


@pytest.mark.parametrize("target", params.get("ml.targets"))
def test_refit_reproduces_committed_model(table, target):
    """A fresh fit on the full 2023 data gives exactly the committed model's 2024 predictions."""
    meta = json.loads(ml.METADATA.read_text(encoding="utf-8"))
    train, test = ml.split(table, target)
    path = ml.MODELS / meta["models"][target]["file"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == meta["models"][target]["sha256"]
    committed = joblib.load(path).predict(test[ml.FEATURES])
    fresh = ml.gbm_model().fit(train[ml.FEATURES], train[target]).predict(test[ml.FEATURES])
    assert np.array_equal(committed, fresh)


def test_report_compares_all_models():
    res = json.loads((ml.RESULTS / "metrics.json").read_text())["targets"]
    assert set(res) == set(params.get("ml.targets"))
    for r in res.values():
        assert set(r["test"]) == set(ml.MODEL_NAMES)
        for m in r["test"].values():
            assert all(math.isfinite(m[k]) for k in ("r2", "rmse", "mae")) and m["n"] > 0
    report = (ml.RESULTS / "report.md").read_text(encoding="utf-8")
    assert all(n.replace("_", " ") in report for n in ml.MODEL_NAMES)
    for fig in ("response_wind_stability.png", "permutation_importance.png", "test_2024_daily.png"):
        assert (ml.RESULTS / fig).stat().st_size > 0


def test_committed_models_match_metadata_and_report(table):
    meta = json.loads(ml.METADATA.read_text(encoding="utf-8"))
    assert meta["features"] == ml.FEATURES
    res = json.loads((ml.RESULTS / "metrics.json").read_text())["targets"]
    for target, m in meta["models"].items():
        path = ml.MODELS / m["file"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == m["sha256"]
        model = joblib.load(path)
        _, test = ml.split(table, target)
        got = ml.metrics(test[target], model.predict(test[ml.FEATURES]))
        want = res[target]["test"]["gradient_boosting"]
        assert got["n"] == want["n"]
        for k in ("r2", "rmse", "mae"):
            assert got[k] == pytest.approx(want[k], rel=1e-9), (target, k)
        assert m["test_metrics"] == want


def _card() -> str:
    return (ml.ROOT / "MODEL_CARD.md").read_text(encoding="utf-8")


def _num(v: float, digits: int) -> str:
    return f"{v:.{digits}f}".replace("-", "\u2212")          # the card prints a typographic minus


def test_card_metric_table_matches_metrics():
    res = json.loads((ml.RESULTS / "metrics.json").read_text())["targets"]
    card = _card()
    label = {"climatology": "climatology", "linear": "ridge", "gradient_boosting": "gradient boosting"}
    for target, r in res.items():
        for name, m in r["test"].items():
            cells = [_num(m["r2"], 3), _num(m["rmse"], 2), _num(m["mae"], 2)]
            lab = label[name]
            if name == "gradient_boosting":
                lab, cells = f"**{lab}**", [f"**{c}**" for c in cells]
            assert f"| {target} | {lab} | " + " | ".join(cells) + " |" in card, (target, name)
        gb = r["test"]["gradient_boosting"]["r2"]
        assert f"{gb:.2f} ({target})" in card                                   # headline test R²
        assert abs(r["train"]["gradient_boosting"]["r2"] - 0.90) < 0.01         # "R² ≈ 0.90" on 2023
        sens = r["sensitivity_gradient_boosting_without_blh"]["r2"]
        assert f"{target} R² {sens:.3f}" in card
    share = {round(100 * r["test_blh_missing_hours"] / r["test"]["gradient_boosting"]["n"]) for r in res.values()}
    assert share == {46} and "46% of the test hours" in card


def test_report_is_generated_from_metrics():
    m = json.loads((ml.RESULTS / "metrics.json").read_text())
    assert ml._report(m["targets"], m["physical_response"]) == (ml.RESULTS / "report.md").read_text(encoding="utf-8")


def test_card_comparison_matches_report():
    """The §3 table is copied from report.md, and the prose quotes the same numbers."""
    report = (ml.RESULTS / "report.md").read_text(encoding="utf-8")
    card = _card()
    rows = {}
    for line in report.split("## Wind and stability response")[1].splitlines():
        if line.startswith("| ") and ("gradient boosting" in line or "Field model" in line):
            assert line in card, line
            cells = [c.strip() for c in line.strip("|").split("|")]
            rows[cells[0]] = cells[1:]                     # wind 1, 6, 9, A, F, F/A
    no2, pm10 = rows["NO2, gradient boosting"], rows["PM10, gradient boosting"]
    loc, tot = rows["Field model, local sources"], rows["Field model, incl. background"]
    assert f"{no2[1]} and {no2[2]} at 6 and 9 m/s, against {loc[1]} and {loc[2]}" in card
    assert f"rises by {round(100 * (float(loc[0]) - 1))}%" in card
    assert f"NO2 F/A {no2[5]} against {loc[5]}" in card
    assert f"(F/A {pm10[5]}; {pm10[2]} at 9 m/s)" in card and f"(F/A {tot[5]}; {tot[2]} at 9 m/s)" in card
    phys = json.loads((ml.RESULTS / "metrics.json").read_text())["physical_response"]
    rng = phys["local_f_over_a_by_direction"]
    assert f"ranges from {rng['min']:.2f} to {rng['max']:.2f}" in card


def test_card_data_shift_numbers(table):
    card = _card()
    by_year = table.groupby(table.index.year)
    veh = by_year["traffic_vehicles"].mean()
    y0, y1 = params.get("ml.train_year"), params.get("ml.test_year")
    assert f"from {veh[y0]:.0f} to {veh[y1]:.0f} vehicles per hour" in card
    assert f"(+{round(100 * (veh[y1] / veh[y0] - 1))}%)" in card
    no2 = by_year["NO2"].mean()
    assert f"Mean NO2 rises from {no2[y0]:.1f} to {no2[y1]:.1f}" in card
    cov = by_year["traffic_vehicles"].apply(lambda v: v.notna().mean())
    assert f"coverage {100 * cov[y0]:.0f}% in {y0}, {100 * cov[y1]:.0f}% in {y1}" in card
