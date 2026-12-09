"""Main-road traffic in front of Arı Gate (Büyükdere Ave.) — calibrated to the İBB hourly traffic density data.

Method: for every hour of 2025 the mean of the same (day class, hour) in the same month of 2024 is taken and
scaled by the January 2024→January 2025 ratio. Count noise is added from a negative binomial distribution
estimated from the 2024 residuals. The same method is validated as a hold-out test against real January 2025 data.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from twin import grid, params
from twin.fetch import HOLIDAYS, HOLIDAYS_2024, TRAFFIC

CLASSES_BY_WEEKDAY = {0: "weekday", 1: "weekday", 2: "weekday", 3: "weekday", 4: "friday", 5: "saturday", 6: "sunday"}
FALLBACK = {"holiday": "sunday", "friday": "weekday", "saturday": "sunday", "sunday": "saturday"}


def raw_cell(cell: str | None = None) -> pd.DataFrame:
    cell = cell or params.get("traffic.mainroad_cell")
    d = pd.read_csv(TRAFFIC)
    d = d[d["GEOHASH"] == cell].copy()
    d.index = pd.DatetimeIndex(pd.to_datetime(d.pop("DATE_TIME"))).tz_localize(params.get("meta.timezone"))
    d = d[~d.index.duplicated()].sort_index()
    return d.rename(columns={"NUMBER_OF_VEHICLES": "vehicles", "AVERAGE_SPEED": "speed",
                             "MINIMUM_SPEED": "speed_min", "MAXIMUM_SPEED": "speed_max"})


def _holidays() -> set[pd.Timestamp]:
    out = set()
    for path in (HOLIDAYS, HOLIDAYS_2024):
        out |= {pd.Timestamp(h["date"]) for h in json.loads(path.read_text(encoding="utf-8"))}
    return out


def _holiday_eve() -> set[pd.Timestamp]:
    dates = [a["date"] for a in params.get("calendar.holiday_eve_halfdays")] + params.get("traffic.holiday_eve_2024")
    return {pd.Timestamp(d) for d in dates}


def day_class(idx: pd.DatetimeIndex) -> np.ndarray:
    hol, holiday_eve = _holidays(), _holiday_eve()
    rule = params.get("traffic.holiday_eve_rule")
    cutoff = params.get("calendar.halfday_start_hour")
    days = idx.tz_localize(None).normalize()
    out = np.array([CLASSES_BY_WEEKDAY[w] for w in idx.weekday], dtype=object)
    is_holiday_eve = days.isin(list(holiday_eve))
    out[is_holiday_eve & (idx.hour < cutoff)] = rule["before"]
    out[is_holiday_eve & (idx.hour >= cutoff)] = rule["after"]
    out[days.isin(list(hol))] = "holiday"
    return out


def _keyed(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["month"], d["cls"], d["hour"] = d.index.month, day_class(d.index), d.index.hour
    return d


def profiles(d: pd.DataFrame, year: int) -> pd.DataFrame:
    """(month, day class, hour) → mean vehicles and speed."""
    k = _keyed(d[d.index.year == year])
    return k.groupby(["month", "cls", "hour"])[["vehicles", "speed"]].mean()


def year_scale(d: pd.DataFrame, month: int, base_year: int, target_year: int) -> float:
    """Ratio of target-year to base-year means over the same (class, hour) cells."""
    a = profiles(d, base_year).loc[month]["vehicles"]
    b = profiles(d, target_year).loc[month]["vehicles"]
    common = a.index.intersection(b.index)
    return float(b[common].mean() / a[common].mean())


def _residuals(d: pd.DataFrame, prof: pd.DataFrame, year: int, col: str) -> tuple[np.ndarray, np.ndarray]:
    k = _keyed(d[d.index.year == year])
    mu = prof.loc[list(zip(k["month"], k["cls"], k["hour"])), col].to_numpy()
    return k[col].to_numpy() - mu, mu


def dispersion(d: pd.DataFrame, prof: pd.DataFrame, year: int) -> float:
    """Negative binomial k: var = μ + μ²/k, method of moments on the 2024 residuals."""
    resid, mu = _residuals(d, prof, year, "vehicles")
    resid2 = resid ** 2
    excess = resid2.mean() - mu.mean()
    k_hat = (mu ** 2).mean() / excess if excess > 0 else np.inf
    return max(k_hat, params.get("traffic.min_nb_dispersion"))


def expected(idx: pd.DatetimeIndex, prof: pd.DataFrame, scale: float, base_month_of) -> pd.DataFrame:
    cls = day_class(idx)
    rows = []
    for t, c in zip(idx, cls):
        m = base_month_of(t)
        key = (m, c, t.hour)
        while key not in prof.index:
            key = (m, FALLBACK[key[1]], t.hour)
        rows.append(prof.loc[key])
    out = pd.DataFrame(rows, index=idx)
    out["vehicles"] *= scale
    out["cls"] = cls
    return out


def _years() -> tuple[int, int, int]:
    """(profile year, target year, scale month) — the first and last month in params."""
    first, last = (pd.Period(m, freq="M") for m in (params.get("traffic.months")[0], params.get("traffic.months")[-1]))
    return first.year, last.year, last.month


def _nb(rng: np.random.Generator, mu: np.ndarray, k: float) -> np.ndarray:
    return rng.negative_binomial(k, k / (k + mu))


def hourly(rng: np.random.Generator) -> tuple[pd.DataFrame, dict]:
    d = raw_cell()
    base_year, target_year, ref_month = _years()
    prof = profiles(d, base_year)
    scale = year_scale(d, ref_month, base_year, target_year)
    k = dispersion(d, prof, base_year)
    idx = grid.hourly_index()
    exp = expected(idx, prof, scale, lambda t: t.month)

    counts = _nb(rng, exp["vehicles"].to_numpy(), k)
    speed_sd = float(np.nanstd(_residuals(d, prof, base_year, "speed")[0]))
    speed = np.clip(exp["speed"].to_numpy() + rng.normal(0, speed_sd, len(idx)),
                    d["speed"].min(), d["speed"].max())
    q = params.get("traffic.scale_quantile")
    expansion = (params.get("traffic.lanes_total") * params.get("traffic.saturation_flow")
                 * params.get("traffic.peak_utilization") / d.loc[d.index.year == base_year, "vehicles"].quantile(q))
    out = pd.DataFrame({"probe_vehicles": counts, "expected_probe": exp["vehicles"].to_numpy(),
                        "avg_speed_kmh": speed, "est_volume": np.rint(counts * expansion).astype(int),
                        "day_class": exp["cls"].to_numpy()}, index=idx)
    meta = {"year_scale": scale, "nb_k": float(k), "speed_sd": speed_sd, "expansion": float(expansion), "base_year": base_year}
    return out, meta


def holdout(rng: np.random.Generator) -> dict:
    """Predict January 2025 from the January 2024 profile × scale; compare with the real data."""
    d = raw_cell()
    base_year, target_year, ref_month = _years()
    prof = profiles(d, base_year)
    real = d[(d.index.year == target_year) & (d.index.month == ref_month)]["vehicles"]
    scale = year_scale(d, ref_month, base_year, target_year)
    exp = expected(real.index, prof, scale, lambda t: ref_month)["vehicles"]
    k = dispersion(d, prof, base_year)
    sim = _nb(rng, exp.to_numpy(), k)
    daily_real, daily_exp = real.groupby(real.index.hour).mean(), exp.groupby(exp.index.hour).mean()
    return {
        "hours": int(len(real)),
        "r_hourly_expected": float(np.corrcoef(real, exp)[0, 1]),
        "r_hourly_simulated": float(np.corrcoef(real, sim)[0, 1]),
        "r_diurnal_profile": float(np.corrcoef(daily_real, daily_exp)[0, 1]),
        "mean_real": float(real.mean()), "mean_sim": float(sim.mean()),
        "mape_hourly_expected": float((abs(real - exp) / real.clip(lower=1)).mean()),
    }


def to_blocks(h: pd.DataFrame) -> pd.DataFrame:
    h = h.assign(block_start=grid.block_start(h.index))
    b = h.groupby("block_start").agg(probe_vehicles=("probe_vehicles", "sum"), expected_probe=("expected_probe", "sum"),
                                     avg_speed_kmh=("avg_speed_kmh", "mean"), est_volume=("est_volume", "sum"))
    b["traffic_index"] = b["probe_vehicles"] / b["probe_vehicles"].mean()
    return b.reset_index()
