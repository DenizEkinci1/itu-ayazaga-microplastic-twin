"""Caches internet sources under data/raw/. The build only reads this cache.

Usage: uv run python -m twin.fetch [--force]
"""
from __future__ import annotations

import html
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

import pandas as pd

from twin import params
from twin.params import ROOT

RAW = ROOT / "data" / "raw"
UA = {"User-Agent": "ayazaga-microplastic-twin/0.1 (student research)"}

METEO = RAW / "openmeteo_2025.json"
ELEVATION = RAW / "elevation_points.json"
HOLIDAYS = RAW / "holidays_2025_TR.json"
HOLIDAYS_2024 = RAW / "holidays_2024_TR.json"
PRAYER = RAW / "prayer_times_2025.json"
EVENTS = RAW / "itu_events_raw.json"
TRAFFIC = RAW / "ibb_traffic_cells.csv"
CAMS = RAW / "cams_2025.json"          # external field-model inputs: CAMS pollen + ERA5 radiation/cloud cover
IBB_CSV_FIELDS = 8      # DATE_TIME, LATITUDE, LONGITUDE, GEOHASH, MIN, MAX, AVG, N
IBB_GEOHASH_COL = 3
# Field labels of the Turkish event page (etkinlik.itu.edu.tr), matched against the source HTML
LABEL_DATE, LABEL_VENUE, LABEL_CATEGORY, LABEL_HIDE = "Tarih", "Mekan", "Etkinlik Kategorisi", "Gizle"


def _get(url: str) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=params.get("fetch.http_timeout_s")) as r:
        return r.read()


def _write_atomic(path: Path, text: str) -> None:
    """Write to a .part file and rename, so an interrupted write never looks like a finished cache file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".part")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def _save(path: Path, obj) -> None:
    _write_atomic(path, json.dumps(obj, ensure_ascii=False, indent=1))


def _span() -> tuple[str, str]:
    periods = params.get("meta.periods")
    return periods[0]["start"], periods[-1]["end"]


def fetch_meteo() -> None:
    ref = params.get("meta.campus_ref")
    start, end = _span()
    q = urllib.parse.urlencode({
        "latitude": ref["lat"], "longitude": ref["lon"], "start_date": start, "end_date": end,
        "hourly": ",".join(params.get("meteo.variables")), "wind_speed_unit": "ms",
        "timezone": params.get("meta.timezone"),
    })
    _save(METEO, json.loads(_get(f"https://archive-api.open-meteo.com/v1/archive?{q}")))


def fetch_elevation() -> None:
    pts = params.get("points")
    q = urllib.parse.urlencode({
        "latitude": ",".join(str(p["lat"]) for p in pts),
        "longitude": ",".join(str(p["lon"]) for p in pts),
    })
    data = json.loads(_get(f"https://api.open-meteo.com/v1/elevation?{q}"))
    _save(ELEVATION, {"source": "Open-Meteo Elevation API (Copernicus DEM GLO-90)",
                      "point_ids": [p["id"] for p in pts], "elevation": data["elevation"]})


def fetch_holidays() -> None:
    _save(HOLIDAYS, json.loads(_get(params.get("calendar.holidays_source"))))


def fetch_holidays_2024() -> None:
    _save(HOLIDAYS_2024, json.loads(_get(params.get("traffic.holidays_2024_source"))))


def fetch_prayer() -> None:
    ref = params.get("meta.campus_ref")
    months = sorted({(m.year, m.month) for p in params.get("meta.periods")
                     for m in pd.period_range(p["start"], p["end"], freq="M")})
    out = {}
    for year, month in months:
        url = params.get("calendar.prayer_api").format(
            year=year, month=month, lat=ref["lat"], lon=ref["lon"], method=params.get("calendar.prayer_method"))
        out[f"{year}-{month:02d}"] = json.loads(_get(url))["data"]
        time.sleep(params.get("events.scrape_delay_s"))
    _save(PRAYER, out)


def _parse_event(page: str) -> dict | None:
    text = html.unescape(re.sub(r"<[^>]+>", "\n", re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S)))
    lines = [x.strip() for x in text.split("\n") if x.strip()]
    if LABEL_DATE not in lines:
        return None
    k = lines.index(LABEL_DATE)
    nxt = lambda key: lines[lines.index(key) + 1] if key in lines and lines.index(key) + 1 < len(lines) else ""
    coords = re.findall(r"^(4\d\.\d{3,})$|^(2\d\.\d{3,})$", "\n".join(lines), flags=re.M)
    lat = next((float(a) for a, _ in coords if a), None)
    lon = next((float(b) for _, b in coords if b), None)
    return {"title": lines[k - 2] if lines[k - 1] == LABEL_HIDE else lines[k - 1],
            "date": nxt(LABEL_DATE), "venue": nxt(LABEL_VENUE), "category": nxt(LABEL_CATEGORY),
            "lat": lat, "lon": lon}


def fetch_events() -> None:
    lo, hi = params.get("events.scrape_id_range")
    url = params.get("events.scrape_url")
    out = []
    for i in range(lo, hi + 1):
        try:
            ev = _parse_event(_get(url.format(id=i)).decode("utf-8", "ignore"))
        except Exception as exc:  # network error: skip the record, it is counted in the report
            out.append({"id": i, "error": str(exc)})
            continue
        if ev:
            out.append({"id": i, "url": url.format(id=i), **ev})
        time.sleep(params.get("events.scrape_delay_s"))
    _save(EVENTS, {"fetched": time.strftime("%Y-%m-%d"), "range": [lo, hi], "events": out})


def fetch_traffic() -> None:
    """Streams the monthly İBB CSV files and keeps only the cells of the points."""
    from twin.points import geohash
    prec = params.get("traffic.geohash_precision")
    cells = {geohash(p["lat"], p["lon"], prec) for p in params.get("points")} | {params.get("traffic.mainroad_cell")}
    res = json.loads(_get(params.get("traffic.ckan_package")))["result"]["resources"]
    urls = {m: next(r["url"] for r in res if r["url"].endswith(f"traffic_density_{m.replace('-', '')}.csv"))
            for m in params.get("traffic.months")}
    tmp = TRAFFIC.with_suffix(".part")
    with tmp.open("w", encoding="utf-8") as out:
        out.write("DATE_TIME,GEOHASH,MINIMUM_SPEED,MAXIMUM_SPEED,AVERAGE_SPEED,NUMBER_OF_VEHICLES\n")
        for month, url in urls.items():
            n = 0
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=params.get("fetch.http_timeout_s")) as r:
                for raw in r:
                    line = raw.decode("utf-8-sig").strip()
                    parts = line.split(",")
                    if len(parts) == IBB_CSV_FIELDS and parts[IBB_GEOHASH_COL] in cells:
                        out.write(",".join([parts[0].strip('"')] + parts[IBB_GEOHASH_COL:]) + "\n")
                        n += 1
            print(f"  {month}: {n} rows")
    tmp.replace(TRAFFIC)


def _openmeteo(base: str, variables: list[str]) -> dict:
    ref = params.get("meta.campus_ref")
    start, end = _span()
    q = urllib.parse.urlencode({
        "latitude": ref["lat"], "longitude": ref["lon"], "start_date": start, "end_date": end,
        "hourly": ",".join(variables), "timezone": params.get("meta.timezone"),
    })
    return json.loads(_get(f"{base}?{q}"))


def fetch_cams() -> None:
    """External field-model inputs in one file: CAMS European pollen forecast (measurement false positives)
    and ERA5 shortwave radiation + cloud cover (stability class)."""
    _save(CAMS, {
        "cams_pollen": _openmeteo("https://air-quality-api.open-meteo.com/v1/air-quality",
                                  params.get("field.pollen.cams_variables")),
        "era5_radiation_cloud": _openmeteo("https://archive-api.open-meteo.com/v1/archive",
                                           params.get("field.extra_meteo_variables")),
    })


JOBS = {METEO: fetch_meteo, ELEVATION: fetch_elevation, HOLIDAYS: fetch_holidays, HOLIDAYS_2024: fetch_holidays_2024,
        PRAYER: fetch_prayer, EVENTS: fetch_events, TRAFFIC: fetch_traffic,
        CAMS: fetch_cams}


def main(force: bool = False) -> None:
    for path, job in JOBS.items():
        if path.exists() and not force:
            print(f"cached: {path.relative_to(ROOT)}")
            continue
        print(f"fetching: {path.relative_to(ROOT)}")
        job()


if __name__ == "__main__":
    main(force="--force" in sys.argv)
