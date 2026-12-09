"""2025 Ayazağa events: scraped from etkinlik.itu.edu.tr + flagged synthetic additions."""
from __future__ import annotations

import json
import re

import numpy as np
import pandas as pd

from twin import params, points
from twin.fetch import EVENTS

DATE_RE = re.compile(r"(\d{1,2}\.\d{1,2}\.\d{4})\s+(\d{1,2}:\d{2})")
OTHER, CAREER_SUMMIT = "other", "career_summit"


def _parse_range(s: str) -> tuple[pd.Timestamp, pd.Timestamp] | None:
    m = DATE_RE.findall(s or "")
    if len(m) != 2:
        return None
    tz = params.get("meta.timezone")
    start, end = (pd.to_datetime(f"{d} {t}", format="%d.%m.%Y %H:%M").tz_localize(tz) for d, t in m)
    return start, end


def _in_scope(start: pd.Timestamp, end: pd.Timestamp) -> bool:
    for p in params.get("meta.periods"):
        lo = pd.Timestamp(p["start"], tz=start.tz)
        hi = pd.Timestamp(p["end"], tz=start.tz) + pd.Timedelta(days=1)
        if start < hi and end >= lo:
            return True
    return False


def _category(source_label: str | None) -> str:
    """Maps the Turkish source category label to English; unknown or empty labels become 'other'."""
    return params.get("events.category_map").get(source_label or "", OTHER)


def _attendance(title: str, category: str) -> int:
    table = params.get("events.attendance_by_category")
    if params.get("events.career_summit_keyword") in title:
        return table[CAREER_SUMMIT]
    return table.get(category, table[OTHER])


def _keyword_point(e: dict) -> int:
    text = f"{e['title']} {e['venue']}"
    for key, pid in params.get("events.keyword_point").items():
        if key in text:
            return pid
    return params.get("events.default_point")


def scraped(pts: pd.DataFrame) -> pd.DataFrame:
    raw = json.loads(EVENTS.read_text(encoding="utf-8"))["events"]
    campus = params.get("events.campus_keyword")
    online = params.get("events.online_keywords")
    rows = []
    for e in raw:
        if "error" in e:
            continue
        rng = _parse_range(e["date"])
        if rng is None or campus not in e["venue"] or any(k in e["venue"] for k in online):
            continue
        start, end = rng
        if not _in_scope(start, end):
            continue
        lat, lon = e.get("lat"), e.get("lon")
        pid, dist = points.nearest(lat, lon, pts) if lat and lon else (_keyword_point(e), np.nan)
        category = _category(e["category"])
        rows.append({
            "event_id": f"itu-{e['id']}", "title": e["title"], "start": start, "end": end,
            "category": category, "venue": e["venue"], "lat": lat, "lon": lon,
            "nearest_point": pid, "distance_to_point_m": round(dist) if dist == dist else np.nan,
            "attendance_est": _attendance(e["title"], category), "attendance_is_assumption": True,
            "synthetic_event": False, "source_url": e["url"],
        })
    return pd.DataFrame(rows)


def synthetic(cal: pd.DataFrame) -> pd.DataFrame:
    rng = np.random.default_rng(params.get("meta.seed"))
    tz = params.get("meta.timezone")
    venue = params.get("events.synthetic_venue_point")
    rows = []
    for spec in params.get("events.synthetic"):
        for p in params.get("meta.periods"):
            pool = cal.loc[p["start"]:p["end"]]
            pool = pool[(pool["academic_period"] == "lecture") & ~pool["is_public_holiday"]]
            if spec["weekday_only"]:
                pool = pool[~pool["is_weekend"]]
            for n, day in enumerate(sorted(rng.choice(pool.index, size=spec["count_per_period"], replace=False))):
                start = pd.Timestamp(day).tz_localize(tz) + pd.Timedelta(hours=spec["start_hour"])
                pid = venue[spec["category"]]
                rows.append({
                    "event_id": f"syn-{p['name']}-{spec['category']}-{n + 1}", "title": spec["title"],
                    "start": start, "end": start + pd.Timedelta(hours=spec["duration_h"]),
                    "category": spec["category"], "venue": f"Near point {pid} (synthetic)",
                    "lat": np.nan, "lon": np.nan, "nearest_point": pid, "distance_to_point_m": np.nan,
                    "attendance_est": spec["attendance"], "attendance_is_assumption": True,
                    "synthetic_event": True, "source_url": None,
                })
    return pd.DataFrame(rows)


def build(cal: pd.DataFrame, pts: pd.DataFrame) -> pd.DataFrame:
    ev = pd.concat([scraped(pts), synthetic(cal)], ignore_index=True)
    ev["duration_days"] = (ev["end"] - ev["start"]).dt.total_seconds() / 86400
    ev["recurring_program"] = ev["duration_days"] > params.get("events.max_single_event_days")
    return ev.sort_values("start").reset_index(drop=True)


def daily_flags(ev: pd.DataFrame, cal: pd.DataFrame) -> pd.DataFrame:
    """Daily event flags to be joined to the calendar (recurring programmes excluded)."""
    active = ev[~ev["recurring_program"]]
    out = pd.DataFrame(index=cal.index)
    out["n_events"] = 0
    out["event_attendance"] = 0
    out["event_ids"] = ""
    for r in active.itertuples():
        days = pd.date_range(r.start.tz_localize(None).normalize(), r.end.tz_localize(None).normalize(), freq="D")
        days = days.intersection(out.index)
        out.loc[days, "n_events"] += 1
        out.loc[days, "event_attendance"] += r.attendance_est
        out.loc[days, "event_ids"] = out.loc[days, "event_ids"].map(lambda s: f"{s};{r.event_id}".lstrip(";"))
    out["has_event"] = out["n_events"] > 0
    return out
