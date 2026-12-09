"""Data-driven regional background for the field model (twin calibration, part A).

The literature background C_bg (params: microplastics.background) is scaled by the coarse-particle level at the
İBB Maslak station: C_bg · (PM10 / PM10_ref)^γ. PM10 comes from
- a 2025 block: the measured Maslak block mean (gaps filled by the scenario model), adjusted by the scenario
  model's response when meteorology sliders are moved away from the block values;
- a manual scenario without data: the scenario model's estimate from the slider meteorology.
Artefacts are written by `uv run python -m twin.calibration`; the model file is checked against its sha256.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass
from functools import lru_cache

import joblib
import numpy as np
import pandas as pd
import sklearn

from twin import params
from twin.params import ROOT

MODELS = ROOT / "models"
SCENARIO_MODEL = MODELS / "maslak_pm10_scenario.joblib"
SERIES_2025 = MODELS / "maslak_pm10_2025_hourly.csv"
CALIBRATION = MODELS / "twin_calibration.json"
PM10_FLOOR_UG_M3 = 1.0              # guards the ratio and the power law against non-positive model output

SOURCE_LITERATURE = "literature constant"
SOURCE_MEASURED = "measured Maslak PM10 (block mean)"
SOURCE_GAPFILLED = "measured Maslak PM10 (block mean, gaps filled by the model)"
SOURCE_ADJUSTED = "measured Maslak PM10, adjusted by the model for the changed sliders"
SOURCE_MODEL = "model estimate from the slider meteorology"


def features() -> list[str]:
    return params.get("calibration.scenario_features")


@lru_cache(maxsize=1)
def calibration() -> dict:
    return json.loads(CALIBRATION.read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def _model():
    """Pickled scikit-learn model: loaded only after its sha256 matches models/twin_calibration.json."""
    want = calibration()["scenario_model"]["sha256"]
    if hashlib.sha256(SCENARIO_MODEL.read_bytes()).hexdigest() != want:
        raise ValueError(f"{SCENARIO_MODEL.name}: sha256 does not match {CALIBRATION.name}; run `uv run python -m twin.calibration`")
    if calibration()["scenario_model"]["sklearn_version"] != sklearn.__version__:
        raise ValueError(f"{SCENARIO_MODEL.name} was saved with scikit-learn {calibration()['scenario_model']['sklearn_version']}, "
                         f"this environment has {sklearn.__version__}; run `uv run python -m twin.calibration`")
    return joblib.load(SCENARIO_MODEL)


@lru_cache(maxsize=1)
def _series() -> pd.DataFrame:
    df = pd.read_csv(SERIES_2025, parse_dates=["time"]).set_index("time")
    return df


@dataclass(frozen=True)
class Anchor:
    """Measured PM10 of a loaded 2025 block and the scenario-model value at that block's meteorology."""
    pm10: float                       # measured (gap-filled) block mean, µg/m³
    pred: float                       # raw scenario-model PM10 at the block's features (not floored)
    features: tuple[float, ...]       # the block's feature values, in features() order
    measured_share: float             # share of measured (not gap-filled) hours


def _row(row: dict[str, float]) -> tuple[float, ...]:
    return tuple(float(row[k]) for k in features())


def predict_raw(row: dict[str, float]) -> float:
    """Scenario-model PM10 (µg/m³) without the floor; the spline + ridge model can go below zero far from the data."""
    x = pd.DataFrame([dict(zip(features(), _row(row)))])
    return float(_model().predict(x)[0])


def predict(row: dict[str, float]) -> float:
    """Scenario-model PM10 (µg/m³) for one set of meteorological features, floored at PM10_FLOOR_UG_M3."""
    return max(predict_raw(row), PM10_FLOOR_UG_M3)


def anchor(pm10: float, measured_share: float, row: dict[str, float]) -> Anchor:
    return Anchor(pm10=pm10, pred=predict_raw(row), features=_row(row), measured_share=measured_share)


def block_pm10(start: pd.Timestamp) -> tuple[float, float] | None:
    """(mean PM10, share of measured hours) of the block starting at start (local time), or None outside 2025 data."""
    ts = start.tz_localize(None) if start.tz is not None else start
    hours = pd.date_range(ts, periods=params.get("meta.block_hours"), freq="h")
    s = _series().reindex(hours)
    if s["pm10_used"].isna().any():
        return None
    return float(s["pm10_used"].mean()), float(s["pm10_measured"].notna().mean())


def scenario_pm10(row: dict[str, float], block: Anchor | None) -> tuple[float, str]:
    """PM10 for a scenario and a label of where it comes from.

    With a loaded block, the measured value is kept while the sliders sit at the block's values; when they move, the
    model's change is added to it (additive, so a near-zero model value at the block cannot inflate the result)."""
    if block is None:
        return predict(row), SOURCE_MODEL
    if _row(row) == block.features:
        return block.pm10, SOURCE_MEASURED if block.measured_share == 1 else SOURCE_GAPFILLED
    return max(block.pm10 + predict_raw(row) - block.pred, PM10_FLOOR_UG_M3), SOURCE_ADJUSTED


def hourly_factor(index: pd.DatetimeIndex) -> np.ndarray:
    """Background multiplier for every hour of the 2025 dataset from the measured (gap-filled) Maslak PM10."""
    idx = index.tz_localize(None) if index.tz is not None else index
    pm10 = _series()["pm10_used"].reindex(idx).to_numpy()
    if np.isnan(pm10).any():
        raise ValueError(f"{SERIES_2025.name} does not cover every dataset hour; run `uv run python -m twin.calibration`")
    return np.array([factor(v) for v in pm10])


def factor(pm10: float) -> float:
    """C_bg multiplier (PM10 / PM10_ref)^γ."""
    ref = params.get("field.calibration.background_pm10_ref_ug_m3")
    return math.pow(max(pm10, PM10_FLOOR_UG_M3) / ref, params.get("microplastics.background_pm10_exponent"))
