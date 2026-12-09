"""Phase 3 — quality of the cached real data for the Maslak model (data/raw/maslak/)."""
import numpy as np
import pandas as pd
import pytest

from twin import ml_data, params

HOURS = pd.date_range(params.get("ml.start"), pd.Timestamp(params.get("ml.end")) + pd.Timedelta(days=1),
                      freq="h", inclusive="left")
MIN_TARGET_COVERAGE = 0.85      # share of hours with a value, per year and target
MIN_TRAFFIC_COVERAGE = params.get("ml.traffic_min_coverage")
BLH_GAP_HOURS = 4368             # 1 Jan–30 Jun 2024 UTC, documented in params.yaml and MODEL_CARD.md
ISTANBUL_UTC_OFFSET_S = 10800


def test_aq_hourly_unique_and_plausible():
    aq = ml_data.load_aq()
    assert aq.index.is_unique and aq.index.is_monotonic_increasing
    assert aq.index.min() >= HOURS[0] and aq.index.max() <= HOURS[-1]
    assert ((aq.index - aq.index.floor("h")) == pd.Timedelta(0)).all()
    for t in params.get("ml.targets"):
        v = aq[t].dropna()
        assert (v > 0).all() and (v < 1000).all(), t
        cov = aq[t].reindex(HOURS).notna().groupby(HOURS.year).mean()
        assert (cov >= MIN_TARGET_COVERAGE).all(), (t, cov.to_dict())


def test_era5_local_time_and_spinup():
    g = ml_data.era5_grid_point()
    assert g["timezone"] == params.get("meta.timezone") and g["utc_offset_seconds"] == ISTANBUL_UTC_OFFSET_S
    e = ml_data.load_era5()
    spin = HOURS[0] - pd.Timedelta(days=params.get("ml.era5_spinup_days"))
    assert e.index.min() == spin and e.index.max() == HOURS[-1]
    assert e.index.is_unique and (e.index.to_series().diff().dropna() == pd.Timedelta(hours=1)).all()


def test_era5_complete_except_documented_blh_gap():
    e = ml_data.load_era5().reindex(HOURS)
    missing = e.isna().sum()
    assert (missing.drop("boundary_layer_height") == 0).all()
    gap = e.index[e["boundary_layer_height"].isna()]
    # the archive gap is 1 Jan–30 Jun 2024 in UTC, i.e. 03:00 local on 1 Jan to 02:00 local on 1 Jul
    assert len(gap) == BLH_GAP_HOURS
    assert gap.min() == pd.Timestamp("2024-01-01 03:00") and gap.max() == pd.Timestamp("2024-07-01 02:00")
    assert e["wind_speed_10m"].between(0, 40).all() and e["wind_direction_10m"].between(0, 360).all()
    assert e["relative_humidity_2m"].between(0, 100).all() and (e["precipitation"] >= 0).all()


def test_traffic_cells_and_coverage():
    tr = ml_data.load_traffic().reindex(HOURS)
    assert "station_vehicles" not in tr.columns          # the station's own cell has no İBB records (documented)
    raw = set(pd.read_csv(ml_data.TRAFFIC, usecols=["GEOHASH"])["GEOHASH"])
    assert raw <= set(params.get("ml.traffic_cells").values())
    usable = [c for c in params.get("ml.traffic_cell_order") if f"{c}_vehicles" in tr
              and (tr[f"{c}_vehicles"].notna().groupby(HOURS.year).mean() >= MIN_TRAFFIC_COVERAGE).all()]
    assert usable, "no cell near the station has enough hourly records"
    for c in usable:
        assert (tr[f"{c}_vehicles"].dropna() >= 0).all()
        assert tr[f"{c}_speed"].dropna().between(0, 250).all()


def test_holidays_cover_both_years():
    h = ml_data.load_holidays()
    assert set(h["date"].dt.year) == {2023, 2024}
    assert pd.Timestamp("2023-04-23") in set(h["date"]) and pd.Timestamp("2024-10-29") in set(h["date"])


def test_academic_terms_partition_the_period():
    terms = params.get("ml.academic_terms")
    starts = [pd.Timestamp(t["start"]) for t in terms]
    ends = [pd.Timestamp(t["end"]) for t in terms]
    assert starts[0] == HOURS[0].normalize() and ends[-1] == HOURS[-1].normalize()
    assert all(e >= s for s, e in zip(starts, ends))
    assert all(s2 == e1 + pd.Timedelta(days=1) for e1, s2 in zip(ends, starts[1:]))  # no gap, no overlap


@pytest.mark.parametrize("name", ["AQ", "ERA5", "TRAFFIC", "HOLIDAYS_2023"])
def test_cached_files_exist(name):
    assert getattr(ml_data, name).exists(), f"run `uv run python -m twin.ml_data` ({name})"
