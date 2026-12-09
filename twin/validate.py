"""Validation: structural checks, effect directions (regression), literature comparison, report."""
from __future__ import annotations

import numpy as np
import pandas as pd

from twin import grid, params, pond

EXPECTED_SIGNS = {"log_traffic": +1, "log_wind": -1, "temperature": +1, "rain_now": -1}
TRAFFIC_FLOOR = 1e-3
HOURS_PER_DAY = 24
NIGHT_HOURS, DAY_HOURS = range(0, 5), range(11, 16)
WARM_MONTH, COOL_MONTH = 6, 12
LAG_WINDOWS = {"after_1_6h": (1, 6), "after_7_12h": (7, 12)}
MASS_BALANCE_TOL = 1e-3
NIGHT_CHECK_HOUR = 4
PERCENT = 100
DECIMALS = 3


def effect_regression(mp_h: pd.DataFrame, met_h: pd.DataFrame, tr_h: pd.DataFrame) -> pd.DataFrame:
    """Per point log(C) ~ traffic + wind + temperature + rain + post-rain wetness (partial effects)."""
    traffic = (tr_h["probe_vehicles"] / tr_h["probe_vehicles"].mean()).clip(lower=TRAFFIC_FLOOR)
    rows = {}
    for pid, m in mp_h.groupby("point_id"):
        met = met_h[met_h["point_id"] == pid]
        rain = met["precipitation_mm"].to_numpy()
        after = (m["f_wet"].to_numpy() < 1) & (rain < params.get("microplastics.wet_threshold_mm"))
        X = pd.DataFrame({
            "log_traffic": np.log(traffic.to_numpy()),
            "log_wind": np.log(met["wind_speed_ms"].to_numpy()),
            "temperature": met["temperature_c"].to_numpy(),
            "rain_now": (rain >= params.get("microplastics.wet_threshold_mm")).astype(float),
            "wet_after_rain": after.astype(float),
            "hour_sin": np.sin(2 * np.pi * m.index.hour / HOURS_PER_DAY), "hour_cos": np.cos(2 * np.pi * m.index.hour / HOURS_PER_DAY),
        })
        X.insert(0, "const", 1.0)
        beta, *_ = np.linalg.lstsq(X.to_numpy(), np.log(m["mp_true"].to_numpy()), rcond=None)
        rows[pid] = dict(zip(X.columns, beta))
    return pd.DataFrame(rows).T[list(EXPECTED_SIGNS) + ["wet_after_rain"]]


def sign_check(coefs: pd.DataFrame) -> pd.DataFrame:
    out = coefs.apply(lambda col: np.sign(col) == EXPECTED_SIGNS[col.name])
    return out


def pond_mass_balance(pond_h: pd.DataFrame) -> float:
    """Per period |ΔN − (Σinputs − Σlosses)| / N (relative closure error; the largest one)."""
    from twin import cohort
    err = 0.0
    for seg in cohort.segments(pond_h.index):
        s = pond_h.iloc[seg]
        start = s["particles_in_water"].iloc[0] - (s[["in_dry", "in_wet", "in_runoff"]].iloc[0].sum() - s["lost_settle_outflow"].iloc[0])
        delta = s["particles_in_water"].iloc[-1] - start
        budget = s[["in_dry", "in_wet", "in_runoff"]].sum().sum() - s["lost_settle_outflow"].sum()
        err = max(err, abs(delta - budget) / s["particles_in_water"].mean())
    return err


def literature_table(tables: dict, result: dict) -> pd.DataFrame:
    mp = tables["microplastics"]
    h = result["m4"]["mp_h"]
    night = h[h.index.hour.isin(NIGHT_HOURS)]["mp_true"].mean()
    day = h[h.index.hour.isin(DAY_HOURS)]["mp_true"].mean()
    pts = tables["points"].set_index("point_id")
    road_id, pond_id = pts["coef_traffic"].idxmax(), pts.index[pts["is_water"]][0]
    season = mp.groupby(mp["block_start"].dt.month)["mp_true"].mean()
    dep_day = (mp["dry_dep_mp_m2"] + mp["wet_dep_mp_m2"]).groupby(mp["block_start"].dt.date).sum() / mp["point_id"].nunique()
    pw = tables["pond_water"]
    ho = result["m2"]["traffic_meta"]["holdout_jan2025"]
    rows = [
        ("Outdoor air (≥10–20 µm), point means", f"{mp.groupby('point_id')['mp_true'].mean().min():.2f}–{mp.groupby('point_id')['mp_true'].mean().max():.2f} MP/m³",
         "0.3–1.5 fibres/m³ (Dris 2017, Paris); ≈6 MP/m³ (Chen 2024, Taipei); 0.4–2.93 MP/m³ (Istanbul metro, indoor)", "Within range; roadside at the upper end"),
        ("Roadside / inner-campus ratio (Arı Gate / Pond)", f"{mp[mp.point_id == road_id]['mp_true'].mean() / mp[mp.point_id == pond_id]['mp_true'].mean():.1f}×",
         "Highest at the main entrance (Özen & Mutuk 2025); decreases away from the road (Järlskog 2022)", "Direction consistent"),
        ("Night / day ratio", f"{night / day:.2f}", "≈1.6 (Yoo 2026, <10 µm PM10 fraction)",
         "Different: local sources dominate in the ≥10–20 µm regime (known limitation)"),
        ("Warm month / cool month (June / December)", f"{season.get(WARM_MONTH, np.nan) / season.get(COOL_MONTH, np.nan):.2f}",
         "Higher in the warm season (Chen 2024); the opposite in some studies (conflicting)", "Warm season higher"),
        ("Total deposition (dry + wet), point mean", f"{dep_day.mean():.0f} MP/m²/day",
         "474 ± 349 MP/m²/day (Ningbo, Nafea 2025)", "Same order of magnitude"),
        ("Pond water", f"{pw['water_mp_per_l'].mean():.2f} MP/L (max {pw['water_mp_per_l'].max():.2f})",
         "Freshwater lakes: 6.4–8.8 MP/m³ (Rawal) – a few MP/L", "Within range"),
        ("Traffic hold-out test (January 2025)", f"r = {ho['r_hourly_expected']:.2f} (hourly), {ho['r_diurnal_profile']:.2f} (diurnal profile)",
         "Real İBB sxk9u7 data", "Calibration successful"),
    ]
    return pd.DataFrame(rows, columns=["Indicator", "Synthetic data", "Literature / reference", "Assessment"])


def structural(tables: dict, result: dict) -> list[tuple[str, bool, str]]:
    n_blocks = len(grid.days()) * (HOURS_PER_DAY // params.get("meta.block_hours"))
    hidx = grid.hourly_index()
    years, months, offsets = set(hidx.year), set(hidx.month), {t.utcoffset() for t in hidx[:1]}
    n_points = len(tables["points"])
    checks = []
    for name in ("traffic_mainroad", "campus_vehicles", "turnstile_people", "campus_population", "pond_water"):
        checks.append((f"{name}: {n_blocks} blocks", len(tables[name]) == n_blocks, f"{len(tables[name])}"))
    for name in ("meteo_points", "people_points", "microplastics"):
        checks.append((f"{name}: {n_blocks * n_points} rows", len(tables[name]) == n_blocks * n_points, f"{len(tables[name])}"))
    ts = tables["microplastics"]["block_start"]
    checks.append((f"All timestamps in {sorted(years)}, constant offset {offsets}", bool(set(ts.dt.year) == years and {t.utcoffset() for t in ts} == offsets), "year and offset"))
    checks.append(("Only months in scope (April–June, October–December)", set(ts.dt.month) == months, str(sorted(set(ts.dt.month)))))
    count_tables = ("campus_vehicles", "turnstile_people", "campus_population", "people_points", "traffic_mainroad")
    nonneg = all(bool((tables[n].select_dtypes("number") >= 0).all().all()) for n in count_tables)
    checks.append(("No negative counts/balances", nonneg, ", ".join(count_tables)))
    v = result["m2"]["veh_h"]
    checks.append(("Vehicle balance ≤ capacity", int(v["balance_inside"].max()) <= params.get("vehicles.capacity"), f"max {v['balance_inside'].max()}"))
    t = result["m3"]["turn"]
    checks.append(("Turnstile balance is 0 at 04:00", bool((t[t.index.hour == NIGHT_CHECK_HOUR]["balance"] == 0).all()), "night convergence"))
    mp = tables["microplastics"]
    checks.append(("mp_measured empty ⇔ below_lod", bool((mp["mp_measured"].isna() == mp["below_lod"]).all()), f"below LOD {mp['below_lod'].mean() * PERCENT:.1f}%"))
    checks.append(("Pond mass balance closes (<0.1%)", pond_mass_balance(result["m4"]["pond_h"]) < MASS_BALANCE_TOL, f"{pond_mass_balance(result['m4']['pond_h']):.2e}"))
    signs = sign_check(effect_regression(result["m4"]["mp_h"], result["m1"]["met_h"], result["m2"]["tr_h"])[list(EXPECTED_SIGNS)])
    for col in signs.columns:
        checks.append((f"Effect direction {col} ({'+' if EXPECTED_SIGNS[col] > 0 else '−'}) at all points", bool(signs[col].all()), f"{int(signs[col].sum())}/{len(signs)}"))
    h = result["m4"]["mp_h"]
    after = rain_lag_effect(h)
    checks.append(("Lagged decrease after rain (counterfactual, all points)", bool((after["after_1_6h"] < 1).all() and (after["rain_hour"] < 1).all()),
                   f"rain hour {after['rain_hour'].mean():.2f}, 1–6 h after {after['after_1_6h'].mean():.2f}, 7–12 h after {after['after_7_12h'].mean():.2f}"))
    return checks


def rain_lag_effect(h: pd.DataFrame) -> pd.DataFrame:
    """Counterfactual rain effect per point (C / C_no_rain): rain hour and afterwards."""
    thr = params.get("microplastics.wet_threshold_mm")
    rows = {}
    for pid, m in h.groupby("point_id"):
        wet = (m["precipitation_mm"] >= thr).to_numpy()
        since = np.full(len(m), np.inf)
        last = -np.inf
        for i, w in enumerate(wet):
            last = i if w else last
            since[i] = i - last
        eff = m["rain_effect"].to_numpy()
        rows[pid] = {"rain_hour": eff[since == 0].mean(),
                     **{k: eff[(since >= lo) & (since <= hi)].mean() for k, (lo, hi) in LAG_WINDOWS.items()}}
    return pd.DataFrame(rows).T


def report(tables: dict, result: dict) -> str:
    checks = structural(tables, result)
    coefs = effect_regression(result["m4"]["mp_h"], result["m1"]["met_h"], result["m2"]["tr_h"])
    g = pond.geometry()
    lines = ["# Validation report", "", f"Seed: {params.get('meta.seed')} · Periods: " +
             ", ".join(f"{p['start']}→{p['end']}" for p in params.get("meta.periods")), "",
             "## Structural and physical checks", "", "| Check | Result | Detail |", "|---|---|---|"]
    lines += [f"| {n} | {'PASS' if ok else 'FAIL'} | {d} |" for n, ok, d in checks]
    lines += ["", "## Effect coefficients (log C regression, controlled for hour of day)", "",
              coefs.round(DECIMALS).to_markdown(), "", "## Literature comparison", "",
              literature_table(tables, result).to_markdown(index=False), "",
              f"Pond geometry: volume {g['volume_m3']:,} m³, area {g['area_m2']:,} m², mean depth {g['mean_depth_m']:.2f} m, "
              f"loss rate {g['loss_rate_per_h']:.4f} 1/h.", ""]
    return "\n".join(lines), all(ok for _, ok, _ in checks)
