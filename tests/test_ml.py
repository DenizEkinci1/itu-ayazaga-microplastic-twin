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


def test_refit_reproduces_committed_model(table):
    """A fresh fit on the full 2023 data gives exactly the committed model's 2024 predictions."""
    meta = json.loads(ml.METADATA.read_text(encoding="utf-8"))
    target = params.get("ml.targets")[0]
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


def test_documents_quote_the_committed_metrics():
    """README/MODEL_CARD/report numbers come from metrics.json (rounded as printed)."""
    res = json.loads((ml.RESULTS / "metrics.json").read_text())["targets"]
    card = (ml.ROOT / "MODEL_CARD.md").read_text(encoding="utf-8")
    report = (ml.RESULTS / "report.md").read_text(encoding="utf-8")
    for target, r in res.items():
        for name, m in r["test"].items():
            assert f"{m['rmse']:.2f}" in card and f"{m['rmse']:.2f}" in report, (target, name)
            assert f"{abs(m['r2']):.3f}" in card, (target, name)
        assert f"{r['sensitivity_gradient_boosting_without_blh']['r2']:.3f}" in card
