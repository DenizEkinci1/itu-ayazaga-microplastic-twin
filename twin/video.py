"""Presentation video: microplastics at 9 points in 4-hour blocks (a spring and a winter week).

Usage: uv run python -m twin.video  →  output/video/ayazaga_microplastics_2025.mp4
Data: build outputs (output/parquet). Map: © OpenStreetMap contributors.
"""
from __future__ import annotations

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from matplotlib.animation import FFMpegWriter  # noqa: E402
from matplotlib.colors import LinearSegmentedColormap, Normalize  # noqa: E402

from twin import io, params, tiles  # noqa: E402

SURFACE, INK, INK2, GRID = "#fcfcfb", "#1f1f1e", "#6b6a63", "#e6e5e0"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a"]
RAMP = ["#b7d3f6", "#86b6ef", "#5598e7", "#2a78d6", "#1c5cab", "#104281", "#0d366b"]  # blue palette 150→700
CMAP = LinearSegmentedColormap.from_list("mp", RAMP)
DPI = 150
MAP_FADE = 0.42
TREND_POINTS = {2: "Arı Gate", 5: "Library", 8: "Pond"}
LABEL_OFFSET = {1: (-10, 16), 2: (0, 18), 3: (0, 18), 4: (-12, 18), 5: (-14, -26), 6: (14, 14),
                7: (0, -26), 8: (16, -18), 9: (14, -22)}
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
DAYS_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
DAY_TYPE = {"lecture": "lecture day", "final": "final exams", "pre_final": "before finals", "spring_break": "spring break",
            "makeup_exams": "make-up exams", "summer_break": "summer break"}
DISCLAIMER = ("SYNTHETIC DATA VISUALISATION — literature-based model, not a measurement  ·  "
              "Meteorology: Open-Meteo 2025  ·  Traffic: İBB open data  ·  Map © OpenStreetMap contributors")


def num(v: float, nd: int = 1) -> str:
    return f"{v:,.{nd}f}"


def load() -> dict:
    d = {n: io.read(n) for n in ("microplastics", "meteo_points", "traffic_mainroad", "campus_population",
                                 "pond_water", "calendar_2025", "points")}
    d["points"] = d["points"].set_index("point_id")
    d["calendar_2025"] = d["calendar_2025"].set_index("date")
    return d


def _day_label(ts: pd.Timestamp, cal: pd.DataFrame) -> str:
    r = cal.loc[ts.tz_localize(None).normalize()]
    if r["is_religious_holiday"] or r["is_public_holiday"]:
        return f"Public holiday · {r['holiday_name']}"
    kind = "Weekend" if r["is_weekend"] else "Weekday"
    return f"{kind} · {DAY_TYPE.get(r['academic_period'], r['academic_period'])}"


def _text(fig, x, y, s, **kw):
    kw.setdefault("color", INK)
    fig.text(x, y, s, **kw)


def draw_card(fig, title: str, lines: list[str]):
    fig.clf()
    fig.patch.set_facecolor(SURFACE)
    _text(fig, 0.07, 0.62, title, fontsize=30, fontweight="bold")
    for i, line in enumerate(lines):
        _text(fig, 0.07, 0.50 - i * 0.07, line, fontsize=16, color=INK2)
    _text(fig, 0.07, 0.06, DISCLAIMER, fontsize=8.5, color=INK2)


def draw_frame(fig, d: dict, bg, extent, block: pd.Timestamp, scene: str, week: tuple[str, str]):
    fig.clf()
    fig.patch.set_facecolor(SURFACE)
    pts, cal = d["points"], d["calendar_2025"]
    mp = d["microplastics"]
    now = mp[mp["block_start"] == block].set_index("point_id")
    met = d["meteo_points"]
    met_now = met[(met["block_start"] == block)].set_index("point_id")
    ref = met_now.loc[pts.index[pts["kind"] == "library_hub"][0]]

    # --- map --------------------------------------------------------------------------------
    ax = fig.add_axes([0.012, 0.075, 0.60, 0.86])
    ax.imshow(bg, extent=extent, interpolation="lanczos")
    b = params.get("video.bbox")
    xl, yl = tiles.mercator([b["south"], b["north"]], [b["west"], b["east"]])
    ax.set_xlim(xl.min(), xl.max())
    ax.set_ylim(yl.max(), yl.min())
    ax.set_axis_off()
    x, y = tiles.mercator(pts["lat"].to_numpy(), pts["lon"].to_numpy())
    lo, hi = params.get("video.mp_color_range")
    norm = Normalize(lo, hi, clip=True)
    vals = now.loc[pts.index, "mp_true"].to_numpy()
    sizes = 180 + 1400 * norm(vals)
    ax.scatter(x, y, s=sizes * 1.9, c=CMAP(norm(vals)), alpha=0.22, linewidths=0, zorder=3)
    ax.scatter(x, y, s=sizes, c=CMAP(norm(vals)), edgecolors="white", linewidths=2, zorder=4)
    stroke = [pe.withStroke(linewidth=3.5, foreground="white")]
    for (pid, p), xi, yi, v, sz in zip(pts.iterrows(), x, y, vals, sizes):
        dx, dy = LABEL_OFFSET[pid]
        radius = np.sqrt(sz) / 2          # marker radius (pt); keep the label off the circle
        dy = np.sign(dy) * max(abs(dy), radius + 14)
        ax.annotate(f"{pid} {p['name'].split(' (')[0].split(' /')[0]}\n{num(v)} MP/m³", (xi, yi),
                    xytext=(dx, dy), textcoords="offset points", ha="center", va="center", fontsize=8.5,
                    color=INK, fontweight="bold", path_effects=stroke, zorder=5)
    cax = fig.add_axes([0.03, 0.105, 0.16, 0.018])
    cb = fig.colorbar(plt.cm.ScalarMappable(norm=norm, cmap=CMAP), cax=cax, orientation="horizontal")
    cb.set_label("Airborne microplastics (MP/m³, ≥10–20 µm)", fontsize=8, color=INK)
    cb.ax.tick_params(labelsize=7, colors=INK2)
    cb.outline.set_visible(False)

    # --- right panel: time ----------------------------------------------------------------------
    X = 0.64
    t = block
    _text(fig, X, 0.925, scene, fontsize=11, color=INK2, fontweight="bold")
    _text(fig, X, 0.875, f"{DAYS[t.dayofweek]}, {t.day} {MONTHS[t.month]} {t.year}", fontsize=19, fontweight="bold")
    blk = params.get("meta.block_hours")
    _text(fig, X, 0.835, f"{t.hour:02d}:00–{(t.hour + blk) % 24:02d}:00  ·  {_day_label(t, cal)}", fontsize=12, color=INK2)
    fri = cal.loc[t.tz_localize(None).normalize(), "friday_prayer_time"]
    if isinstance(fri, str) and t.hour <= int(fri[:2]) < t.hour + blk:
        _text(fig, X, 0.805, f"Friday prayer {fri} — campus entry peak", fontsize=10, color=SERIES[1])

    # --- weather ------------------------------------------------------------------------------------
    rain = ref["precipitation_mm"]
    _text(fig, X, 0.745, f"{num(ref['temperature_c'])} °C", fontsize=22, fontweight="bold")
    _text(fig, X + 0.105, 0.757, f"Wind {num(ref['wind_speed_ms'])} m/s", fontsize=11)
    _text(fig, X + 0.105, 0.727, f"Rain {num(rain)} mm / 4 h" if rain > 0 else "No rain", fontsize=11,
          color=SERIES[0] if rain > 0 else INK2, fontweight="bold" if rain > 0 else "normal")
    wax = fig.add_axes([X + 0.25, 0.705, 0.07, 0.085])
    wax.set_xlim(-1, 1), wax.set_ylim(-1, 1), wax.set_aspect("equal"), wax.set_axis_off()
    wax.add_patch(plt.Circle((0, 0), 0.95, fill=False, color=GRID, lw=1.5))
    to = np.radians(ref["wind_direction_deg"] + 180)
    wax.annotate("", xy=(0.8 * np.sin(to), 0.8 * np.cos(to)), xytext=(-0.8 * np.sin(to), -0.8 * np.cos(to)),
                 arrowprops=dict(arrowstyle="-|>", color=INK, lw=2.2, mutation_scale=16))
    wax.text(0, 1.08, "N", ha="center", va="bottom", fontsize=7, color=INK2)

    # --- indicators ------------------------------------------------------------------------------
    tr = d["traffic_mainroad"].set_index("block_start").loc[block]
    pop = d["campus_population"].set_index("block_start").loc[block]
    pond = d["pond_water"].set_index("block_start").loc[block]
    leaf = met_now["leaf_index"].mean()
    bars = [("Main-road traffic (Büyükdere)", tr["traffic_index"] / 2.2, f"{int(tr['est_volume']):,} vehicles / 4 h"),
            ("Campus population", pop["total_population_mean"] / 12000, f"{int(pop['total_population_mean']):,} people"),
            ("Pond water", pond["water_mp_per_l"] / 0.35, f"{num(pond['water_mp_per_l'], 2)} MP/L"),
            ("Tree leaves", leaf, "in leaf" if leaf > 0.66 else ("falling" if leaf > 0.05 else "bare"))]
    for i, (lab, frac, val) in enumerate(bars):
        yb = 0.635 - i * 0.062
        _text(fig, X, yb + 0.018, lab, fontsize=9.5, color=INK2)
        _text(fig, 0.985, yb + 0.018, val, fontsize=9.5, ha="right", fontweight="bold")
        bax = fig.add_axes([X, yb, 0.345, 0.012])
        bax.set_xlim(0, 1), bax.set_axis_off()
        bax.barh(0, 1, color=GRID, height=1)
        bax.barh(0, min(max(frac, 0), 1), color=SERIES[0], height=1)

    # --- weekly trend ------------------------------------------------------------------------
    lax = fig.add_axes([X + 0.01, 0.12, 0.335, 0.215])
    wk = mp[(mp["block_start"] >= pd.Timestamp(week[0], tz=t.tz)) &
            (mp["block_start"] < pd.Timestamp(week[1], tz=t.tz) + pd.Timedelta(days=1))]
    for (pid, name), col in zip(TREND_POINTS.items(), SERIES):
        s = wk[wk["point_id"] == pid].set_index("block_start")["mp_true"]
        lax.plot(s.index, s.values, color=col, lw=1.8, label=name)
        cur = s.loc[:t]
        lax.plot(cur.index[-1:], cur.values[-1:], "o", color=col, ms=6, mec="white", mew=1.5)
    lax.axvline(t, color=INK2, lw=1, ls=":")
    lax.legend(loc="lower right", ncol=3, fontsize=8, frameon=False, bbox_to_anchor=(1.0, 1.0))
    lax.set_title("Weekly trend (MP/m³)", loc="left", fontsize=10, color=INK, fontweight="bold", pad=24)
    lax.set_facecolor(SURFACE)
    for sp in ("top", "right"):
        lax.spines[sp].set_visible(False)
    for sp in ("left", "bottom"):
        lax.spines[sp].set_color(GRID)
    lax.tick_params(labelsize=7.5, colors=INK2)
    lax.grid(axis="y", color=GRID, lw=0.8)
    days = pd.date_range(week[0], week[1], freq="D", tz=t.tz)
    lax.set_xticks(days, [DAYS_SHORT[x.dayofweek] for x in days])
    lax.set_xlim(days[0], days[-1] + pd.Timedelta(days=1))

    _text(fig, 0.012, 0.028, DISCLAIMER, fontsize=7.5, color=INK2)


def main() -> None:
    d = load()
    tiles.fetch()
    img, extent = tiles.mosaic()
    bg = (img * (1 - MAP_FADE) + 255 * MAP_FADE).astype(np.uint8)
    fps = params.get("video.fps")
    cards = params.get("video.card_seconds")
    w, h = params.get("video.size")
    out = io.OUT / "video"
    out.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(w / DPI, h / DPI), dpi=DPI)
    writer = FFMpegWriter(fps=fps, codec="libx264", extra_args=["-pix_fmt", "yuv420p", "-crf", "18"],
                          metadata={"title": "İTÜ Ayazağa microplastic digital twin — 2025 (synthetic)"})
    mp = d["microplastics"]
    means = mp.groupby("point_id")["mp_true"].mean().sort_values(ascending=False)
    scenes = [("SPRING · leafed period, lecture week", "Spring week", "trees in full leaf, lectures running, some rainy days"),
              ("WINTER · leaves fallen", "Winter week", "leafless canopy, strong rain event")]
    tz = params.get("meta.timezone")
    with writer.saving(fig, out / "ayazaga_microplastics_2025.mp4", DPI):
        draw_card(fig, "İTÜ Ayazağa · Airborne Microplastics",
                  ["Digital twin — synthetic 2025 data, 9 points, 4-hour blocks",
                   "Effects of traffic · people · wind · rain · leaves · pond",
                   "Comparison of a spring and a winter week"])
        for _ in range(int(cards["title"] * fps)):
            writer.grab_frame()
        for (label, card_title, card_sub), week in zip(scenes, params.get("video.weeks")):
            start, end = (pd.Timestamp(x) for x in week)
            draw_card(fig, card_title, [f"{start.day}–{end.day} {MONTHS[end.month]} {end.year}", card_sub])
            for _ in range(int(cards["scene"] * fps)):
                writer.grab_frame()
            blocks = sorted(mp[(mp["block_start"] >= pd.Timestamp(week[0], tz=tz)) &
                               (mp["block_start"] < pd.Timestamp(week[1], tz=tz) + pd.Timedelta(days=1))]["block_start"].unique())
            for blk in blocks:
                draw_frame(fig, d, bg, extent, pd.Timestamp(blk), label, week)
                writer.grab_frame()
        top = [f"{pid} {d['points'].loc[pid, 'name'].split(' (')[0]}: {num(v)} MP/m³" for pid, v in means.head(3).items()]
        lowest = d["points"].loc[means.index[-1], "name"].split(" (")[0]
        draw_card(fig, "Summary (April–June + October–December 2025)",
                  ["Highest: " + " · ".join(top),
                   f"Lowest: {lowest} {num(means.iloc[-1])} MP/m³ · all points: ≈55% drop during rain, recovery within 12 h",
                   "Details and assumptions: DATA_CARD.md · params.yaml"])
        for _ in range(int(cards["outro"] * fps)):
            writer.grab_frame()
    # single frame for the presentation cover
    first_week = params.get("video.weeks")[0]
    draw_frame(fig, d, bg, extent, pd.Timestamp(first_week[0], tz=tz) + pd.Timedelta(days=1, hours=8), scenes[0][0], first_week)
    fig.savefig(out / "sample_frame.png", dpi=DPI)
    plt.close(fig)
    print(f"video: {out / 'ayazaga_microplastics_2025.mp4'}")


if __name__ == "__main__":
    main()
