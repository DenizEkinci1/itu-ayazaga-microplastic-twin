import numpy as np
import pandas as pd

from twin import params

N_BLOCKS = 183 * 6


def test_traffic_blocks_and_types(tables):
    t = tables["traffic_mainroad"]
    assert len(t) == N_BLOCKS and not t.isna().any().any()
    for c in ("probe_vehicles", "est_volume"):
        assert t[c].dtype.kind == "i" and (t[c] >= 0).all()
    assert t["block_start"].dt.year.eq(2025).all()


def test_traffic_calibration_holdout(result):
    h = result["m2"]["traffic_meta"]["holdout_jan2025"]
    assert h["hours"] == 744
    assert h["r_hourly_expected"] > 0.8 and h["r_diurnal_profile"] > 0.9
    assert abs(h["mean_sim"] / h["mean_real"] - 1) < 0.1


def test_traffic_diurnal_and_daytype(result):
    h = result["m2"]["tr_h"]
    by_hour = h.groupby(h.index.hour)["probe_vehicles"].mean()
    assert by_hour.idxmin() in (2, 3, 4) and by_hour.loc[7:9].max() > 2 * by_hour.min()
    wk = h[h["day_class"] == "weekday"]["probe_vehicles"].mean()
    assert h[h["day_class"] == "sunday"]["probe_vehicles"].mean() < wk
    assert h[h["day_class"] == "holiday"]["probe_vehicles"].mean() < wk


def test_vehicle_balance_identity_and_bounds(result):
    v = result["m2"]["veh_h"]
    bal, e, x = (v[c].to_numpy() for c in ("balance_inside", "entries_total", "exits_total"))
    jump = np.flatnonzero(np.diff(v.index) != pd.Timedelta(hours=1))
    diff = np.diff(bal) - (e[1:] - x[1:])
    diff[jump] = 0  # June→October period change: the balance restarts from the base
    assert (diff == 0).all()
    assert (bal >= 0).all() and bal.max() <= params.get("vehicles.capacity")
    assert all(v[c].dtype.kind == "i" for c in v.columns)


def test_vehicle_gates_sum_to_total(result):
    v = result["m2"]["veh_h"]
    gates = [g for g in params.get("vehicles.gate_share")]
    assert (sum(v[f"entries_gate_{g}"] for g in gates) == v["entries_total"]).all()
    assert (sum(v[f"exits_gate_{g}"] for g in gates) == v["exits_total"]).all()


def test_vehicle_night_convergence(result):
    v = result["m2"]["veh_h"]
    night = v[v.index.hour == 4]
    assert ((night["balance_inside"] - night["resident_base"]).abs() < 0.1 * v["balance_inside"].max()).all()


def test_friday_prayer_peak(result):
    v = result["m2"]["veh_h"]
    cal = result["m1"]["cal"]
    fri = v[v.index.dayofweek == 4]
    thu = v[v.index.dayofweek == 3]
    noon_hours = {int(t[:2]) for t in cal.loc[cal["is_friday"], "friday_prayer_time"]}
    arrival = [h - 1 for h in noon_hours] + list(noon_hours)
    assert fri[fri.index.hour.isin(arrival)]["entries_total"].mean() > thu[thu.index.hour.isin(arrival)]["entries_total"].mean()


def test_event_peak(result):
    v = result["m2"]["veh_h"]
    day = v.loc["2025-04-14"]            # Career Summit, spring 2025 (14–16 April, Monday)
    other = v.loc["2025-04-07"]           # the previous Monday
    assert day["entries_total"].sum() > other["entries_total"].sum()


def test_vehicle_blocks(tables):
    b = tables["campus_vehicles"]
    assert len(b) == N_BLOCKS and (b.select_dtypes("number") >= 0).all().all()
