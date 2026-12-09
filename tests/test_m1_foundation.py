import ast
from pathlib import Path

import pandas as pd

from twin import grid, params

ROOT = Path(__file__).resolve().parent.parent
N_DAYS = 91 + 92
BLOCKS_PER_DAY = 6
N_POINTS = 9


# --- params -----------------------------------------------------------------
def test_every_param_has_source_or_assumption():
    assert params.validate(params.load()) == []
    assert len(params.assumptions()) > 0


def test_field_section_schema():
    tree = params.load()
    assert params.validate_field(tree) == []
    broken = {**tree, "field": {**tree["field"], "sliders": {"value": {"x": [5, 1, 1]}}}}
    assert params.validate_field(broken) == ["field.sliders.x: must be [min < max, step > 0]"]


def test_field_speed_factor_continuous():
    """The EMEP S_T(V) pieces are continuous at 40 and 90 km/h (≤0.002)."""
    s = params.get("field.tyre.speed_factor")
    at = lambda v: s["slope"] * v + s["intercept"]
    assert abs(at(s["v_low_kmh"]) - s["s_low"]) < 0.002
    assert abs(at(s["v_high_kmh"]) - s["s_high"]) < 0.002


def _named_constant_nodes(tree) -> set[int]:
    """Nodes of values assigned to module-level UPPER_CASE constants (structural constants)."""
    ids = set()
    for stmt in tree.body:
        if isinstance(stmt, ast.Assign) and all(
                isinstance(t, (ast.Name, ast.Tuple)) for t in stmt.targets):
            names = [n.id for t in stmt.targets for n in ([t] if isinstance(t, ast.Name) else t.elts)]
            if all(n.isupper() for n in names):
                ids |= {id(n) for n in ast.walk(stmt.value)}
    return ids


def test_no_magic_numbers_in_code():
    """Model constants live only in params.yaml; code may only contain structural values such as 0/1/2 and
    named module-level (UPPER_CASE) structural constants."""
    allowed = {0, 1, 2, 5, 360, 86400, 6_371_000}
    presentation_only = {"plots.py", "video.py", "ml_plots.py"}   # visual layout values such as figure size/font are not model constants
    offenders = []
    for f in (ROOT / "twin").glob("*.py"):
        if f.name in presentation_only:
            continue
        tree = ast.parse(f.read_text(encoding="utf-8"))
        named = _named_constant_nodes(tree)
        for node in ast.walk(tree):
            if id(node) in named:
                continue
            if isinstance(node, ast.Constant) and type(node.value) in (int, float) and not isinstance(node.value, bool):
                if isinstance(node.value, float) and node.value not in (0.0, 1.0, 100.0):
                    offenders.append(f"{f.name}:{node.lineno} {node.value}")
                elif isinstance(node.value, int) and node.value not in allowed:
                    offenders.append(f"{f.name}:{node.lineno} {node.value}")
    assert offenders == [], offenders


# --- time grid -----------------------------------------------------------
def test_hourly_grid():
    idx = grid.hourly_index()
    assert len(idx) == N_DAYS * 24
    assert set(idx.month) == {4, 5, 6, 10, 11, 12}
    assert {t.utcoffset() for t in idx} == {pd.Timedelta(hours=3)}  # no DST
    for p in params.get("meta.periods"):
        part = idx[(idx >= pd.Timestamp(p["start"], tz=idx.tz)) & (idx <= pd.Timestamp(p["end"] + " 23:00", tz=idx.tz))]
        assert (part[1:] - part[:-1] == pd.Timedelta(hours=1)).all()


def test_blocks(m1):
    met = m1["meteo_points"]
    assert len(met) == N_DAYS * BLOCKS_PER_DAY * N_POINTS
    assert set(met["block_start"].dt.hour) == {0, 4, 8, 12, 16, 20}
    assert not met.duplicated(["block_start", "point_id"]).any()


# --- points -------------------------------------------------------------------
def test_points(m1):
    pts = m1["points"].set_index("point_id")
    assert list(pts.index) == list(range(1, 10))
    assert pts.loc[2, "coef_traffic"] == pts["coef_traffic"].max()          # Arı Gate has the highest traffic
    assert pts.loc[5, "coef_people"] == pts["coef_people"].max()            # the library has the most people
    assert pts.loc[2, "coef_traffic"] / pts.loc[5, "coef_traffic"] == 5     # user example 5x / x
    assert pts.loc[8, "is_water"] and pts["is_water"].sum() == 1
    assert pts["elevation_m"].notna().all() and pts.loc[9, "elevation_m"] == pts["elevation_m"].min()


# --- calendar -----------------------------------------------------------------------
def test_calendar_holidays(m1):
    cal = m1["calendar_2025"].set_index("date")
    hol = set(cal.index[cal["is_public_holiday"]].strftime("%m-%d"))
    assert hol == {"04-01", "04-23", "05-01", "05-19", "06-06", "06-07", "06-08", "06-09", "10-29"}
    holiday_eve = set(cal.index[cal["is_holiday_eve_halfday"]].strftime("%m-%d"))
    assert holiday_eve == {"06-05", "10-28"}  # 29.03 is out of scope
    assert (cal.loc[cal["is_religious_holiday"]].index.strftime("%m-%d") == ["04-01", "06-06", "06-07", "06-08", "06-09"]).all()


def test_calendar_academic(m1):
    cal = m1["calendar_2025"].set_index("date")
    assert cal.loc["2025-04-02", "academic_period"] == "spring_break"
    assert cal.loc["2025-04-07", "academic_period"] == "lecture"
    assert cal.loc["2025-06-16", "academic_period"] == "final"
    assert cal.loc["2025-06-30", "academic_period"] == "summer_break"
    assert cal.loc["2025-10-01", "is_orientation"]
    assert (cal.loc["2025-10-01":"2025-12-31", "academic_period"] == "lecture").all()


def test_friday_prayer_shifts(m1):
    cal = m1["calendar_2025"].set_index("date")
    fri = cal.loc[cal["is_friday"], "friday_prayer_time"]
    assert len(fri) == 26 and fri.notna().all()
    minutes = fri.map(lambda s: int(s[:2]) * 60 + int(s[3:]))
    assert minutes.nunique() > 5                          # not a fixed hour
    assert minutes.between(12 * 60 + 40, 13 * 60 + 30).all()  # Istanbul noon at UTC+3
    assert cal.loc[~cal["is_friday"], "friday_prayer_time"].isna().all()


# --- events ---------------------------------------------------------------------
def test_events(m1):
    ev = m1["events_2025"]
    real = ev[~ev["synthetic_event"]]
    assert len(real) > 0
    assert real["source_url"].str.startswith("https://etkinlik.itu.edu.tr/").all()
    assert real["venue"].str.contains("Ayazağa").all()
    assert not real["venue"].str.contains("Taşkışla|Maçka|Gümüşsuyu|Tuzla").any()
    syn = ev[ev["synthetic_event"]]
    assert syn["source_url"].isna().all() and syn["title"].str.contains("synthetic").all()
    assert ev["attendance_is_assumption"].all()
    assert ev["category"].isin(set(params.get("events.category_map").values()) | {"other"}).all()   # English categories
    months = pd.concat([ev["start"].dt.month, ev["end"].dt.month])
    assert months.isin([3, 4, 5, 6, 9, 10, 11, 12]).all()


# --- meteorology ------------------------------------------------------------------------
def test_meteo_real_and_complete(m1):
    met = m1["meteo_points"]
    assert not met.isna().any().any()
    assert met["relative_humidity"].between(0, 100).all()
    assert (met["precipitation_mm"] >= 0).all() and (met["wind_speed_ms"] > 0).all()
    assert met["temperature_c"].between(-15, 45).all()


def test_meteo_point_adjustments(m1):
    met = m1["meteo_points"]
    pts = m1["points"].set_index("point_id")
    mean_t = met.groupby("point_id")["temperature_c"].mean()
    assert mean_t.idxmax() == pts["elevation_m"].idxmin()   # the lowest point is the warmest
    assert mean_t.idxmin() == pts["elevation_m"].idxmax()
    # leaf effect: for the same grid wind the canopy factor is higher in leafless December
    cf = met.groupby([met["block_start"].dt.month, "point_id"])["canopy_factor"].mean().unstack()
    assert (cf.loc[12] > cf.loc[6]).all()
    assert cf.loc[12, 9] > cf.loc[6, 9]
    # pond: smaller daily temperature swing, higher humidity
    h = met.pivot_table(index="block_start", columns="point_id", values="temperature_c")
    amp = h.groupby(h.index.date).agg(lambda s: s.max() - s.min()).mean()
    assert amp[8] < amp[7]
    rh = met.groupby("point_id")["relative_humidity"].mean()
    assert rh[8] > rh[7]


def test_buildings_layer(m1):
    b = m1["buildings"]
    assert list(b.columns) == list(params.get("buildings.schema"))
    assert len(b) > 0 and (b["height_m"] > 0).all() and (b["footprint_m2"] > 0).all()
    assert b["source"].notna().all()                                   # every height is sourced or an ASSUMPTION
    assert 0 < b["in_campus"].sum() < len(b)                            # off-campus buildings (Maslak towers) are separated
    assert not b.loc[b["name"].fillna("").str.contains("Spine Tower"), "in_campus"].any()
