"""Entry–exit cohort simulator (shared by vehicles and pedestrians).

Every entering unit leaves after a log-normal dwell time; if it is still inside at the forced exit hour
(e.g. 03:00) it leaves at that hour. Entries are rejected when the capacity is full. The balance follows
exactly, for every hour,
    balance(t) = balance(t−1) + accepted_entries(t) + fixed_entries(t) − exits(t) − fixed_exits(t);
exits only come from earlier entries, so the balance cannot become negative.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from twin import params

HOURS_PER_DAY = 24


@dataclass
class Result:
    entries: np.ndarray      # accepted (dwell cohort + fixed cohorts)
    exits: np.ndarray
    balance: np.ndarray      # number inside at the end of the hour
    rejected: np.ndarray


def dwell_median_by_hour(medians: dict, buckets: dict) -> np.ndarray:
    out = np.zeros(HOURS_PER_DAY)
    for name, (lo, hi) in buckets.items():
        out[lo:hi] = medians[name]
    return out


def segments(idx: pd.DatetimeIndex) -> list[slice]:
    """Contiguous hourly segments (April–June, October–December)."""
    gaps = np.flatnonzero((idx[1:] - idx[:-1]) != pd.Timedelta(hours=1)) + 1
    bounds = [0, *gaps.tolist(), len(idx)]
    return [slice(a, b) for a, b in zip(bounds[:-1], bounds[1:])]


def deadline_offsets(idx: pd.DatetimeIndex, forced_hour: int, cutoff_hour: np.ndarray | None) -> np.ndarray:
    """For each hour, the latest number of hours after which an entrant leaves."""
    h = idx.hour.to_numpy()
    off = np.where(h < forced_hour, forced_hour - h, HOURS_PER_DAY - h + forced_hour)
    if cutoff_hour is not None:  # holiday eve: morning entrants leave after the cut-off hour
        has = ~np.isnan(cutoff_hour) & (h < np.nan_to_num(cutoff_hour, nan=HOURS_PER_DAY))
        off = np.where(has, np.minimum(off, np.nan_to_num(cutoff_hour, nan=HOURS_PER_DAY) - h + 1), off)
    return off.astype(int)


def simulate(idx: pd.DatetimeIndex, demand: np.ndarray, dwell_median: np.ndarray, sigma: float,
             forced_hour: int, capacity: int, rng: np.random.Generator, base: int = 0,
             fixed_in: np.ndarray | None = None, fixed_out: np.ndarray | None = None,
             cutoff_hour: np.ndarray | None = None) -> Result:
    n = len(idx)
    fixed_in = np.zeros(n, int) if fixed_in is None else fixed_in
    fixed_out = np.zeros(n, int) if fixed_out is None else fixed_out
    deadline = deadline_offsets(idx, forced_hour, cutoff_hour)
    med = dwell_median[idx.hour.to_numpy()]
    entries, exits, balance, rejected = np.zeros(n, int), np.zeros(n, int), np.zeros(n, int), np.zeros(n, int)
    for seg in segments(idx):
        schedule = np.zeros(seg.stop - seg.start + HOURS_PER_DAY + 1, int)
        inside = base
        for j, i in enumerate(range(seg.start, seg.stop)):
            out = schedule[j] + fixed_out[i]
            out = min(out, inside)                      # safety: nobody can leave who is not inside
            inside -= out
            room = max(capacity - inside - fixed_in[i], 0)
            admitted = min(int(demand[i]), room)
            rejected[i] = int(demand[i]) - admitted
            if admitted:
                dwell = rng.lognormal(np.log(med[i]), sigma, admitted)
                off = np.minimum(np.maximum(np.ceil(dwell).astype(int), 1), deadline[i])
                np.add.at(schedule, j + off, 1)
            inside += admitted + fixed_in[i]
            entries[i], exits[i], balance[i] = admitted + fixed_in[i], out, inside
    return Result(entries, exits, balance, rejected)


def fixed_cohort(idx: pd.DatetimeIndex, arrivals: list[tuple[pd.Timestamp, pd.Timestamp, int]]) -> tuple[np.ndarray, np.ndarray]:
    """Turns a list of (arrival, departure, count) into hourly fixed entry/exit arrays."""
    pos = pd.Series(np.arange(len(idx)), index=idx)
    fin, fout = np.zeros(len(idx), int), np.zeros(len(idx), int)
    for arrive, leave, count in arrivals:
        a, b = arrive.floor("h"), leave.floor("h")
        if a in pos.index and b in pos.index and b > a and count > 0:
            fin[pos[a]] += count
            fout[pos[b]] += count
    return fin, fout


def split(rng: np.random.Generator, totals: np.ndarray, shares: dict) -> dict:
    """Distributes hourly totals over the gates multinomially (integers, total preserved)."""
    keys = list(shares)
    p = np.array([shares[k] for k in keys], float)
    parts = np.array([rng.multinomial(t, p / p.sum()) for t in totals])
    return {k: parts[:, j] for j, k in enumerate(keys)}


def daily_demand(idx: pd.DatetimeIndex, daily_mean: pd.Series, profile_weekday: list, profile_weekend: list,
                 weekend_like: pd.Series, k_daily: float, rng: np.random.Generator,
                 hour_factor: pd.DataFrame | None = None) -> np.ndarray:
    """Daily negative binomial total → hourly multinomial distribution."""
    out = np.zeros(len(idx), int)
    days = idx.tz_localize(None).normalize()
    wk, we = np.asarray(profile_weekday, float), np.asarray(profile_weekend, float)
    for day in daily_mean.index:
        sel = np.flatnonzero(days == day)
        if not len(sel):
            continue
        w = (we if weekend_like[day] else wk)[idx.hour[sel]].copy()
        if hour_factor is not None:
            w *= hour_factor.loc[day].to_numpy()[idx.hour[sel]]
        mu = daily_mean[day] * w.sum() / (we if weekend_like[day] else wk).sum()
        total = rng.negative_binomial(k_daily, k_daily / (k_daily + mu)) if mu > 0 else 0
        out[sel] = rng.multinomial(total, w / w.sum()) if w.sum() > 0 else 0
    return out


def to_blocks(idx: pd.DatetimeIndex, cols: dict, sum_cols: list, last_cols: list, block_start) -> pd.DataFrame:
    df = pd.DataFrame(cols, index=idx)
    df["block_start"] = block_start(idx)
    agg = {c: "sum" for c in sum_cols} | {c: "last" for c in last_cols}
    return df.groupby("block_start").agg(agg).reset_index()


def weekend_like(cal: pd.DataFrame) -> pd.Series:
    return cal["is_weekend"] | cal["is_public_holiday"]


def day_multiplier(cal: pd.DataFrame, period_mult: dict, daytype_mult: dict) -> pd.Series:
    m = cal["academic_period"].map(period_mult).astype(float)
    m = m.where(~cal["is_weekend"], m * daytype_mult["weekend"])
    m = m.where(~cal["is_public_holiday"], m * daytype_mult["holiday"])
    m = m.where(~cal["is_religious_holiday"], cal["academic_period"].map(period_mult).astype(float) * daytype_mult["religious_holiday"])
    return m


def holiday_eve_hour_factor(cal: pd.DataFrame, factor: float) -> pd.DataFrame:
    cut = params.get("calendar.halfday_start_hour")
    f = pd.DataFrame(1.0, index=cal.index, columns=range(HOURS_PER_DAY))
    f.loc[cal["is_holiday_eve_halfday"], list(range(cut, HOURS_PER_DAY))] = factor
    return f


def holiday_eve_cutoff(idx: pd.DatetimeIndex, cal: pd.DataFrame) -> np.ndarray:
    days = idx.tz_localize(None).normalize()
    is_holiday_eve = cal["is_holiday_eve_halfday"].reindex(days).to_numpy()
    return np.where(is_holiday_eve, float(params.get("calendar.halfday_start_hour")), np.nan)
