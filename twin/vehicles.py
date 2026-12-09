"""Campus vehicle entries and exits per gate (1 Akademik, 3 1773, 9 Etiler + İstinye) and the vehicle balance inside."""
from __future__ import annotations

import numpy as np
import pandas as pd

from twin import cohort, grid, params


def _hm(t: str) -> pd.Timedelta:
    h, m = t.split(":")
    return pd.Timedelta(hours=int(h), minutes=int(m))


def friday_arrivals(cal: pd.DataFrame, count_param: str, rng: np.random.Generator) -> list:
    tz = params.get("meta.timezone")
    before = pd.Timedelta(minutes=params.get("vehicles.friday_arrive_before_min"))
    after = pd.Timedelta(minutes=params.get("vehicles.friday_leave_after_min"))
    out = []
    for day, r in cal[cal["is_friday"]].iterrows():
        noon = pd.Timestamp(day).tz_localize(tz) + _hm(r["friday_prayer_time"])
        out.append((noon - before, noon + after, int(rng.poisson(params.get(count_param)))))
    return out


def event_arrivals(ev: pd.DataFrame, per_person: float, rng: np.random.Generator) -> list:
    """(arrival, departure, count) for each event day; recurring programmes excluded."""
    before = pd.Timedelta(hours=params.get("vehicles.event_arrive_before_h"))
    out = []
    for r in ev[~ev["recurring_program"]].itertuples():
        start_t = r.start - r.start.normalize()
        end_t = r.end - r.end.normalize()
        if end_t <= start_t:  # record past midnight / multi-day: assumed daily end
            end_t = pd.Timedelta(hours=params.get("events.default_end_hour"))
        for day in pd.date_range(r.start.normalize(), r.end.normalize(), freq="D"):
            a, b = day + start_t - before, day + end_t
            if b <= a:
                continue
            out.append((a, b, int(rng.poisson(r.attendance_est * per_person))))
    return out


def resident_flows(idx: pd.DatetimeIndex, cal: pd.DataFrame, cars: int, rng: np.random.Generator):
    """Staff-housing cars: leave during the day and return in the evening (balance base = staff-housing cars)."""
    share = params.get("vehicles.resident_commute_share")
    leave, ret = params.get("vehicles.resident_leave_hours"), params.get("vehicles.resident_return_hours")
    tz = params.get("meta.timezone")
    arrivals = []
    for day, r in cal.iterrows():
        kind = "weekend" if (r["is_weekend"] or r["is_public_holiday"]) else "weekday"
        n = rng.binomial(cars, share[kind])
        out_h = rng.integers(leave[kind][0], leave[kind][1], n)
        back_h = rng.integers(ret[kind][0], ret[kind][1], n)
        d0 = pd.Timestamp(day).tz_localize(tz)
        # a staff-housing car first leaves, then returns: in the fixed cohort "entry" is the return and "exit" the departure
        for o, b in zip(out_h, back_h):
            arrivals.append((d0 + pd.Timedelta(hours=int(o)), d0 + pd.Timedelta(hours=int(b)), 1))
    pos = pd.Series(np.arange(len(idx)), index=idx)
    res_out, res_in = np.zeros(len(idx), int), np.zeros(len(idx), int)
    for o, b, _ in arrivals:
        res_out[pos[o]] += 1
        res_in[pos[b]] += 1
    return res_in, res_out


def build(cal: pd.DataFrame, ev: pd.DataFrame, rng: np.random.Generator) -> tuple[pd.DataFrame, pd.DataFrame]:
    idx = grid.hourly_index()
    daily = params.get("vehicles.daily_entries_weekday") * cohort.day_multiplier(
        cal, params.get("vehicles.period_multiplier"), params.get("vehicles.daytype_multiplier"))
    demand = cohort.daily_demand(
        idx, daily, params.get("vehicles.entry_profile_weekday"), params.get("vehicles.entry_profile_weekend"),
        cohort.weekend_like(cal), params.get("vehicles.nb_dispersion_daily"), rng,
        cohort.holiday_eve_hour_factor(cal, params.get("vehicles.holiday_eve_afternoon_entry_factor")))

    fixed = friday_arrivals(cal, "vehicles.friday_prayer_vehicles", rng) + event_arrivals(
        ev, params.get("vehicles.event_car_share") / params.get("vehicles.car_occupancy"), rng)
    fin, fout = cohort.fixed_cohort(idx, fixed)
    cars = int(round(params.get("vehicles.staff_housing_households") * params.get("vehicles.cars_per_household")))
    res_in, res_out = resident_flows(idx, cal, cars, rng)

    dwell = cohort.dwell_median_by_hour(params.get("vehicles.dwell_median_h"), params.get("vehicles.bucket_hours"))
    res = cohort.simulate(idx, demand, dwell, params.get("vehicles.dwell_sigma_log"),
                          params.get("vehicles.forced_exit_hour"), params.get("vehicles.capacity"), rng,
                          base=cars, fixed_in=fin + res_in, fixed_out=fout + res_out,
                          cutoff_hour=cohort.holiday_eve_cutoff(idx, cal))
    shares = params.get("vehicles.gate_share")
    ent, ex = cohort.split(rng, res.entries, shares), cohort.split(rng, res.exits, shares)
    cols = {"entries_total": res.entries, "exits_total": res.exits, "balance_inside": res.balance,
            "rejected": res.rejected, "resident_base": np.full(len(idx), cars)}
    for g in shares:
        cols[f"entries_gate_{g}"], cols[f"exits_gate_{g}"] = ent[g], ex[g]
    hourly = pd.DataFrame(cols, index=idx)
    sums = [c for c in cols if c.startswith(("entries", "exits")) or c == "rejected"]
    blocks = cohort.to_blocks(idx, cols, sums, ["balance_inside", "resident_base"], grid.block_start)
    return hourly, blocks
