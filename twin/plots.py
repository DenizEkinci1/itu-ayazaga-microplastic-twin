"""Summary charts (PNG, output/plots/). Colours: validated categorical palette (at most 3 series; 9 points → small multiples)."""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from twin import io, validate  # noqa: E402

SURFACE, INK, INK2, GRID = "#fcfcfb", "#1f1f1e", "#6b6a63", "#e6e5e0"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]   # validate_palette.js: light PASS (aqua contrast warning → label + legend)
LINE_W, DPI = 2.0, 150
REF_DAY = "weekday_lecture"


def _style():
    plt.rcParams.update({
        "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
        "axes.edgecolor": GRID, "axes.labelcolor": INK2, "xtick.color": INK2, "ytick.color": INK2,
        "text.color": INK, "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.8,
        "axes.spines.top": False, "axes.spines.right": False, "font.size": 9, "axes.titlesize": 10,
        "axes.titleweight": "bold", "legend.frameon": False, "lines.linewidth": LINE_W,
    })


def _save(fig, name):
    out = io.OUT / "plots"
    out.mkdir(parents=True, exist_ok=True)
    fig.tight_layout()
    fig.savefig(out / f"{name}.png", dpi=DPI)
    plt.close(fig)


def _day_type(idx, cal):
    return cal["day_type"].reindex(idx.tz_localize(None).normalize()).to_numpy()


def diurnal(result):
    cal = result["m1"]["cal"]
    series = {
        "Main road, İBB probabilistic vehicles / h": result["m2"]["tr_h"]["probe_vehicles"],
        "Arı Gate turnstile entries / h": result["m3"]["turn"]["entries"],
        "Vehicles inside the campus": result["m2"]["veh_h"]["balance_inside"],
        "Total campus population": result["m3"]["pop"]["total_population"],
    }
    fig, axes = plt.subplots(2, 2, figsize=(10, 6.5))
    for ax, (title, s) in zip(axes.flat, series.items()):
        dt = _day_type(s.index, cal)
        wk = s[dt == REF_DAY]
        we = s[pd.Series(dt).str.startswith("weekend").to_numpy()]
        for (lab, part), col in zip([("Weekday lecture day", wk), ("Weekend", we)], SERIES):
            prof = part.groupby(part.index.hour).mean()
            ax.plot(prof.index, prof.values, color=col, label=lab)
        ax.set_title(title, loc="left")
        ax.set_xticks(range(0, 24, 4))
        ax.set_xlabel("Hour")
    axes.flat[0].legend(loc="upper left")
    fig.suptitle("Diurnal profiles (2025, April–June + October–December)", x=0.01, ha="left", fontweight="bold")
    _save(fig, "01_diurnal_profiles")


def weekly(result):
    tr = result["m2"]["tr_h"]["probe_vehicles"]
    mp = result["m4"]["mp_h"]
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, s, title in [(axes[0], tr.groupby(tr.index.dayofweek).mean(), "Main-road traffic (vehicles/h, mean)"),
                         (axes[1], mp.groupby(mp.index.dayofweek)["mp_true"].mean(), "Airborne microplastics, mean of 9 points (MP/m³)")]:
        ax.bar(range(7), s.values, color=SERIES[0], width=0.7)
        ax.set_xticks(range(7), days)
        ax.grid(axis="x", visible=False)
        ax.set_title(title, loc="left")
        for i, v in enumerate(s.values):
            ax.annotate(f"{v:.0f}" if v > 10 else f"{v:.2f}", (i, v), xytext=(0, 3), textcoords="offset points",
                        ha="center", fontsize=8, color=INK2)
    _save(fig, "02_weekly_profile")


def seasonal_points(tables):
    mp = tables["microplastics"]
    pts = tables["points"].set_index("point_id")
    season = np.where(mp["block_start"].dt.month <= 6, "Spring (Apr–Jun)", "Winter (Oct–Dec)")
    m = mp.assign(season=season).groupby(["point_id", "season"])["mp_true"].mean().unstack()
    order = m.mean(axis=1).sort_values().index
    y = np.arange(len(order))
    h = 0.38
    fig, ax = plt.subplots(figsize=(8.5, 5))
    for k, (col, c) in enumerate(zip(m.columns, SERIES)):
        vals = m.loc[order, col].to_numpy()
        ax.barh(y + (k - 0.5) * (h + 0.02), vals, height=h, color=c, label=col)
    ax.set_yticks(y, [f"{i} · {pts.loc[i, 'name']}" for i in order])
    ax.grid(axis="y", visible=False)
    ax.set_xlabel("MP/m³ (≥10–20 µm), block mean")
    ax.set_title("Mean microplastics by point and season", loc="left")
    ax.legend(loc="lower right")
    _save(fig, "03_points_by_season")


def friday_event(result):
    v = result["m2"]["veh_h"]
    cal = result["m1"]["cal"]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.8))
    fri, thu = v[v.index.dayofweek == 4], v[v.index.dayofweek == 3]
    for (lab, part), col in zip([("Friday", fri), ("Thursday", thu)], SERIES):
        p = part.groupby(part.index.hour)["entries_total"].mean()
        axes[0].plot(p.index, p.values, color=col, label=lab)
    noon = cal.loc[cal["is_friday"], "friday_prayer_time"].map(lambda s: int(s[:2]) + int(s[3:]) / 60)
    axes[0].axvspan(noon.min(), noon.max(), color=GRID, zorder=0, label="Friday noon-prayer window")
    axes[0].set_title("Vehicle entries to the campus: Friday vs Thursday", loc="left")
    axes[0].legend(loc="upper right")
    t = result["m3"]["turn"]["entries"]
    for (lab, day), col in zip([("14 Apr Career Summit", "2025-04-14"), ("7 Apr ordinary Monday", "2025-04-07")], SERIES):
        d = t.loc[day]
        axes[1].plot(d.index.hour, d.values, color=col, label=lab)
    axes[1].set_title("Arı Gate turnstile entries: event day vs ordinary day", loc="left")
    axes[1].legend(loc="upper right")
    for ax in axes:
        ax.set_xlabel("Hour")
        ax.set_xticks(range(0, 24, 4))
    _save(fig, "04_friday_and_events")


def drivers(result):
    h = result["m4"]["mp_h"]
    pts = result["m1"]["pts"]
    road_id = pts["coef_traffic"].idxmax()
    tr = result["m2"]["tr_h"]["probe_vehicles"]
    met = result["m1"]["met_h"]
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.8))
    ari = h[h["point_id"] == road_id]
    axes[0].hexbin(tr.to_numpy(), ari["mp_true"].to_numpy(), gridsize=35, cmap="Blues", mincnt=1, linewidths=0)
    axes[0].set_xlabel("Main-road vehicles/h (İBB probabilistic)")
    axes[0].set_ylabel("MP/m³")
    axes[0].set_title(f"{pts.loc[road_id, 'name']}: traffic ↔ microplastics", loc="left")
    wind = met["wind_speed_ms"].to_numpy()
    bins = np.quantile(wind, np.linspace(0, 1, 11))
    grp = pd.Series(h["mp_true"].to_numpy()).groupby(np.digitize(wind, bins[1:-1])).mean()
    mid = [np.median(wind[np.digitize(wind, bins[1:-1]) == k]) for k in grp.index]
    axes[1].plot(mid, grp.values, color=SERIES[0], marker="o", markersize=5)
    axes[1].set_xlabel("Point wind speed (m/s), decile median")
    axes[1].set_ylabel("MP/m³ (9 points)")
    axes[1].set_title("Dilution by wind", loc="left")
    eff = validate.rain_lag_effect(h).mean()
    labels = ["Rain hour", "1–6 h after", "7–12 h after"]
    axes[2].bar(range(3), eff.values, color=SERIES[0], width=0.6)
    axes[2].axhline(1, color=INK2, linewidth=1, linestyle="--")
    axes[2].set_xticks(range(3), labels)
    axes[2].grid(axis="x", visible=False)
    axes[2].set_ylim(0, 1.1)
    axes[2].set_title("Rain effect (C / C_no_rain)", loc="left")
    for i, v in enumerate(eff.values):
        axes[2].annotate(f"{v:.2f}", (i, v), xytext=(0, 3), textcoords="offset points", ha="center", fontsize=8, color=INK2)
    _save(fig, "05_microplastic_drivers")


def diurnal_points(result, tables):
    h = result["m4"]["mp_h"]
    cal = result["m1"]["cal"]
    pts = tables["points"].set_index("point_id")
    dt = _day_type(h.index, cal)
    fig, axes = plt.subplots(3, 3, figsize=(11, 8), sharey=True)
    for ax, pid in zip(axes.flat, pts.index):
        m = h[(h["point_id"] == pid).to_numpy()]
        d = dt[(h["point_id"] == pid).to_numpy()]
        for (lab, mask), col in zip([("Weekday lecture", d == REF_DAY),
                                     ("Weekend", pd.Series(d).str.startswith("weekend").to_numpy())], SERIES):
            p = m[mask].groupby(m[mask].index.hour)["mp_true"].mean()
            ax.plot(p.index, p.values, color=col, label=lab)
        ax.set_title(f"{pid} · {pts.loc[pid, 'name']}", loc="left", fontsize=9)
        ax.set_xticks(range(0, 24, 6))
    axes.flat[0].legend(loc="upper left", fontsize=8)
    fig.suptitle("Hourly microplastic profile (MP/m³) by point", x=0.01, ha="left", fontweight="bold")
    _save(fig, "06_point_diurnal_microplastics")


def pond_plot(result):
    ph = result["m4"]["pond_h"]
    pts = result["m1"]["pts"]
    rain = result["m1"]["met_h"]
    rain = rain[rain["point_id"] == pts.index[pts["is_water"]][0]]["precipitation_mm"]
    fig, axes = plt.subplots(2, 2, figsize=(11, 5), sharex="col", gridspec_kw={"height_ratios": [2, 1]})
    for col, (start, end) in enumerate([("2025-04-01", "2025-06-30"), ("2025-10-01", "2025-12-31")]):
        w = ph.loc[start:end, "water_mp_per_l"]
        axes[0, col].plot(w.index, w.values, color=SERIES[0], linewidth=1.2)
        axes[0, col].set_title(f"Pond water MP/L ({start[:7]} → {end[:7]})", loc="left")
        r = rain.loc[start:end]
        axes[1, col].bar(r.index, r.values, width=0.04, color=SERIES[1])
        axes[1, col].set_ylabel("Rain mm/h")
        axes[1, col].tick_params(axis="x", rotation=30)
    _save(fig, "07_pond")


def measured_vs_true(tables):
    mp = tables["microplastics"]
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ok = mp[~mp["below_lod"]]
    ax.scatter(ok["mp_true"], ok["mp_measured"], s=8, color=SERIES[0], alpha=0.35, linewidths=0, label="Measured (above LOD)")
    lo = mp[mp["below_lod"]]
    ax.scatter(lo["mp_true"], lo["mp_measured_lod_sub"], s=8, color=SERIES[1], alpha=0.35, linewidths=0, label="Below LOD (LOD/2)")
    mx = mp["mp_true"].max()
    ax.plot([0, mx], [0, mx], color=INK2, linewidth=1, linestyle="--")
    ax.axhline(mp["lod_mp_m3"].iloc[0], color=INK2, linewidth=1, linestyle=":")
    ax.annotate("LOD", (mx, mp["lod_mp_m3"].iloc[0]), xytext=(-20, 4), textcoords="offset points", fontsize=8, color=INK2)
    ax.set_xlabel("True MP/m³")
    ax.set_ylabel("Sensor (measured) MP/m³")
    ax.set_title("Sensor measurement vs true value (4 h block)", loc="left")
    ax.legend(loc="upper left")
    _save(fig, "08_measured_vs_true")


def all_plots(result):
    _style()
    tables = result["tables"]
    diurnal(result)
    weekly(result)
    seasonal_points(tables)
    friday_event(result)
    drivers(result)
    diurnal_points(result, tables)
    pond_plot(result)
    measured_vs_true(tables)
