"""Arı Gate turnstile, dormitory + staff-housing base population, total campus population and people density per point."""
from __future__ import annotations

import numpy as np
import pandas as pd

from twin import cohort, grid, params
from twin.vehicles import event_arrivals, friday_arrivals

REFERENCE_DAY_TYPE = "weekday_lecture"


def turnstile(cal: pd.DataFrame, ev: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    idx = grid.hourly_index()
    daily = params.get("people.turnstile_daily_entries_weekday") * presence_day(cal)
    demand = cohort.daily_demand(
        idx, daily, params.get("people.entry_profile_weekday"), params.get("people.entry_profile_weekend"),
        cohort.weekend_like(cal), params.get("people.nb_dispersion_daily"), rng,
        cohort.holiday_eve_hour_factor(cal, params.get("vehicles.holiday_eve_afternoon_entry_factor")))
    fixed = friday_arrivals(cal, "people.friday_prayer_people", rng) + event_arrivals(
        ev, params.get("people.event_share_via_ari"), rng)
    fin, fout = cohort.fixed_cohort(idx, fixed)
    dwell = cohort.dwell_median_by_hour(params.get("people.dwell_median_h"), params.get("vehicles.bucket_hours"))
    res = cohort.simulate(idx, demand, dwell, params.get("people.dwell_sigma_log"),
                          params.get("people.forced_exit_hour"), params.get("people.capacity"), rng,
                          fixed_in=fin, fixed_out=fout, cutoff_hour=cohort.holiday_eve_cutoff(idx, cal))
    return pd.DataFrame({"entries": res.entries, "exits": res.exits, "balance": res.balance,
                         "rejected": res.rejected}, index=idx)


def presence_day(cal: pd.DataFrame) -> pd.Series:
    """Daily campus activity multiplier (weekday lecture day = 1)."""
    return cohort.day_multiplier(cal, params.get("people.period_multiplier"), params.get("people.daytype_multiplier"))


def dorm_occupancy(cal: pd.DataFrame) -> pd.Series:
    anchors = params.get("people.dorm_occupancy_anchors")
    year = cal.index[0].year
    x = [pd.Timestamp(f"{year}-{k}").dayofyear for k in anchors]
    occ = pd.Series(np.interp(cal.index.dayofyear, x, list(anchors.values())), index=cal.index)
    return occ.where(~cal["is_religious_holiday"], occ * params.get("people.religious_holiday_dorm_factor"))


def staff_housing_occupancy(cal: pd.DataFrame) -> pd.Series:
    o = params.get("people.staff_housing_occupancy")
    occ = pd.Series(o["normal"], index=cal.index)
    occ[cal["academic_period"].isin(["makeup_exams", "summer_break"])] = o["late_june"]
    occ[cal["is_religious_holiday"]] = o["religious_holiday"]
    return occ


def base_population(cal: pd.DataFrame, idx: pd.DatetimeIndex) -> pd.DataFrame:
    dorm = params.get("people.dorm")
    staff_housing_cap = params.get("vehicles.staff_housing_households") * params.get("people.staff_housing_persons_per_household")
    days = idx.tz_localize(None).normalize()
    occ = dorm_occupancy(cal).reindex(days).to_numpy()
    housing_occ = staff_housing_occupancy(cal).reindex(days).to_numpy()
    lo, hi = params.get("people.evening_hours")
    away = np.where((idx.hour >= lo) & (idx.hour < hi), params.get("people.base_offcampus_evening"), 0.0)
    dorm_res = np.rint((dorm["vadi"] + dorm["other"]) * occ).astype(int)
    staff_housing_res = np.rint(staff_housing_cap * housing_occ).astype(int)
    return pd.DataFrame({
        "vadi_residents": np.rint(dorm["vadi"] * occ).astype(int),
        "dorm_residents": dorm_res,
        "staff_housing_residents": staff_housing_res,
        "base_present": np.rint((dorm_res + staff_housing_res) * (1 - away)).astype(int),
    }, index=idx)


def campus_population(base: pd.DataFrame, turn: pd.DataFrame, veh: pd.DataFrame) -> pd.DataFrame:
    """Total = base (dormitory + staff housing residents on campus) + Arı Gate turnstile balance (user definition)."""
    visitors_cars = np.maximum(veh["balance_inside"] - veh["resident_base"], 0)
    occupants = np.rint(visitors_cars * params.get("vehicles.car_occupancy")).astype(int)
    total = base["base_present"] + turn["balance"]
    return pd.DataFrame({**base, "turnstile_balance": turn["balance"], "total_population": total,
                         "vehicle_occupants_est": occupants, "total_incl_vehicle_occupants": total + occupants},
                        index=base.index)


def _profile(kind: str, idx: pd.DatetimeIndex, rest: np.ndarray) -> np.ndarray:
    prof = params.get("people.kind_profile")[kind]
    wk, we = np.asarray(prof["weekday"]), np.asarray(prof["weekend"])
    return np.where(rest, we[idx.hour], wk[idx.hour])


def _normalise(a: np.ndarray, idx: pd.DatetimeIndex, day_type: np.ndarray) -> np.ndarray:
    """The peak of the mean diurnal profile of a weekday lecture day = 1."""
    ref = pd.Series(a[day_type == REFERENCE_DAY_TYPE]).groupby(idx.hour[day_type == REFERENCE_DAY_TYPE]).mean()
    return a / ref.max()


def activity(idx, cal, pts, turn, veh, pond_met, base) -> pd.DataFrame:
    """Relative human activity by point type (peak ≈ 1)."""
    days = idx.tz_localize(None).normalize()
    c = cal.reindex(days)
    rest = cohort.weekend_like(cal).reindex(days).to_numpy()
    day_type = c["day_type"].to_numpy()
    pres = presence_day(cal).reindex(days).to_numpy()
    boost = np.where(c["academic_period"].isin(["final", "pre_final"]), params.get("people.final_library_boost"), 1.0)
    out = {}
    for pid, p in pts.iterrows():
        if p.kind == "pedestrian_gate":
            a = (turn["entries"] + turn["exits"]).to_numpy(float)
        elif p.kind == "vehicle_gate":
            a = (veh[f"entries_gate_{pid}"] + veh[f"exits_gate_{pid}"]).to_numpy(float)
        elif p.kind == "dormitory":
            a = _profile("dormitory", idx, rest) * base["vadi_residents"].to_numpy()
        elif p.kind == "library_hub":
            a = _profile("library_hub", idx, rest) * pres * boost
        elif p.kind in ("faculty", "lab"):
            a = _profile(p.kind, idx, rest) * pres
        elif p.kind == "pond":
            lo, hi = params.get("people.pond_comfort_temp")
            t = pond_met["temperature_c"].to_numpy()
            weather = np.where(pond_met["precipitation_mm"].to_numpy() > 0, params.get("people.pond_rain_factor"), 1.0)
            weather = weather * np.where((t < lo) | (t > hi), params.get("people.pond_cold_factor"), 1.0)
            a = _profile("pond", idx, rest) * base["base_present"].to_numpy() * weather
        else:
            raise ValueError(f"Unknown point type: {p.kind}")
        out[pid] = _normalise(a, idx, day_type)
    return pd.DataFrame(out, index=idx)


def people_points(act: pd.DataFrame, pts: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Number of people around a point (~50 m): Poisson(coefficient × unit × activity)."""
    unit = params.get("people.people_unit")
    frames = []
    for pid in act.columns:
        mu = pts.loc[pid, "coef_people"] * unit * act[pid].to_numpy()
        frames.append(pd.DataFrame({"point_id": pid, "activity": act[pid].to_numpy(),
                                    "people_nearby": rng.poisson(mu)}, index=act.index))
    return pd.concat(frames)


def points_to_blocks(h: pd.DataFrame) -> pd.DataFrame:
    h = h.assign(block_start=grid.block_start(h.index))
    b = h.groupby(["block_start", "point_id"]).agg(activity=("activity", "mean"),
                                                   people_mean=("people_nearby", "mean"),
                                                   person_hours=("people_nearby", "sum"))
    b["people_nearby"] = np.rint(b.pop("people_mean")).astype(int)
    return b.reset_index()
