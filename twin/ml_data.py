"""Real hourly inputs for the Maslak model (2023–2024), cached under data/raw/maslak/.

- İBB air-quality web service: hourly concentrations at the İBB Maslak station (PM10, NO2, …).
- Open-Meteo / ERA5: hourly meteorology at the station, from ml.era5_spinup_days before ml.start (dry-days spin-up).
- İBB Hourly Traffic Density Data Set: vehicle count and speed in the geohash cells of ml.traffic_cells (the station's
  own cell has no records; the cells that do are sxk9u3, sxk9ud, sxk9u9 and the Arı Gate cell sxk9u7).
- Nager.Date: public holidays of 2023 (2024 is already cached for the 2025 dataset).
- For the twin calibration (twin.calibration): the same air-quality and ERA5 series for the 2025 dataset period.

Usage: uv run python -m twin.ml_data [--force]
Monthly traffic files (≈120 MB each) are streamed and filtered; finished months are kept in data/cache/maslak_traffic/
(one folder per cell set) so an interrupted download resumes; --force also clears them. All files are written
atomically (.part, then rename).
"""
from __future__ import annotations

import hashlib
import http.client
import io
import json
import shutil
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from twin import params
from twin.fetch import HOLIDAYS_2024, IBB_CSV_FIELDS, IBB_GEOHASH_COL, RAW, UA, _get, _save, _write_atomic
from twin.params import ROOT

DIR = RAW / "maslak"
AQ = DIR / "ibb_aq_maslak_2023_2024.csv"
ERA5 = DIR / "era5_maslak_2023_2024.json"
TRAFFIC = DIR / "ibb_traffic_maslak_2023_2024.csv"
HOLIDAYS_2023 = DIR / "holidays_2023_TR.json"
AQ_2025 = DIR / "ibb_aq_maslak_2025.csv"
ERA5_2025 = DIR / "era5_maslak_2025.json"
HOLIDAY_FILES = (HOLIDAYS_2023, HOLIDAYS_2024)
TRAFFIC_PARTS = ROOT / "data" / "cache" / "maslak_traffic"
NEWLINE = "\n"
AQ_TIME_FORMAT = "%d.%m.%Y %H:%M:%S"
HASH_CHARS = 12
TRAFFIC_HEADER = "DATE_TIME,GEOHASH,MINIMUM_SPEED,MAXIMUM_SPEED,AVERAGE_SPEED,NUMBER_OF_VEHICLES\n"


def _span() -> tuple[pd.Timestamp, pd.Timestamp]:
    return pd.Timestamp(params.get("ml.start")), pd.Timestamp(params.get("ml.end"))


def span_2025() -> tuple[pd.Timestamp, pd.Timestamp]:
    """First and last day of the 2025 dataset periods (meta.periods)."""
    periods = params.get("meta.periods")
    return pd.Timestamp(periods[0]["start"]), pd.Timestamp(periods[-1]["end"])


HTTP_CLIENT_ERROR, HTTP_SERVER_ERROR = 400, 500


def _get_json(url: str):
    """GET and parse JSON, retrying transient failures (network, timeouts, truncated bodies, 5xx, a text page
    instead of JSON). Client errors (4xx) are not retried."""
    attempts = params.get("ml.request_attempts")
    if attempts < 1:
        raise ValueError("ml.request_attempts must be at least 1")
    for i in range(attempts):
        try:
            return json.loads(_get(url))
        except urllib.error.HTTPError as e:
            if HTTP_CLIENT_ERROR <= e.code < HTTP_SERVER_ERROR or i == attempts - 1:
                raise
            err = e
        except (OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            if i == attempts - 1:
                raise
            err = e
        print(f"  retry {i + 1} after {type(err).__name__}: {err}", flush=True)
        time.sleep(params.get("ml.request_pause_s") * (i + 1))
    raise AssertionError("unreachable")


def fetch_aq(span: tuple[pd.Timestamp, pd.Timestamp] | None = None, path: Path = AQ) -> None:
    """Weekly requests (longer ranges return text instead of JSON); overlapping end hours are de-duplicated."""
    st = params.get("ml.station")
    start, end = span or _span()
    end = end + pd.Timedelta(days=1)
    step = pd.Timedelta(days=params.get("ml.aq_chunk_days"))
    pollutants = params.get("ml.aq_pollutants")
    rows = []
    t = start
    while t < end:
        t2 = min(t + step, end)
        q = urllib.parse.urlencode({"StationId": st["id"], "StartDate": t.strftime(AQ_TIME_FORMAT),
                                    "EndDate": t2.strftime(AQ_TIME_FORMAT)})
        for rec in _get_json(f"{params.get('ml.aq_api')}?{q}"):
            conc = rec.get("Concentration") or {}
            rows.append({"time": rec["ReadTime"], **{p: conc.get(p) for p in pollutants}})
        time.sleep(params.get("ml.request_pause_s"))
        t = t2
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"])
    df = df[(df["time"] >= start) & (df["time"] < end)].drop_duplicates("time").sort_values("time")
    _write_atomic(path, df.to_csv(index=False, date_format="%Y-%m-%dT%H:%M:%S", lineterminator="\n"))
    print(f"  {len(df)} hourly records")


def fetch_era5(span: tuple[pd.Timestamp, pd.Timestamp] | None = None, path: Path = ERA5) -> None:
    st = params.get("ml.station")
    start, end = span or _span()
    start = start - pd.Timedelta(days=params.get("ml.era5_spinup_days"))
    q = urllib.parse.urlencode({
        "latitude": st["lat"], "longitude": st["lon"], "start_date": start.date(), "end_date": end.date(),
        "hourly": ",".join(params.get("ml.era5_variables")), "models": params.get("ml.era5_model"),
        "wind_speed_unit": "ms",
        "timezone": params.get("meta.timezone"),
    })
    _save(path, _get_json(f"https://archive-api.open-meteo.com/v1/archive?{q}"))


def fetch_holidays_2023() -> None:
    _save(HOLIDAYS_2023, _get_json(params.get("ml.holidays_source").format(year=_span()[0].year)))


def _months() -> list[str]:
    return [p.strftime("%Y%m") for p in pd.period_range(params.get("ml.traffic_months_from"),
                                                       params.get("ml.traffic_months_to"), freq="M")]


def _parts_dir(cells: set[str]) -> Path:
    """Cached monthly parts depend on the cell filter: one folder per cell set."""
    return TRAFFIC_PARTS / hashlib.sha256(",".join(sorted(cells)).encode()).hexdigest()[:HASH_CHARS]


def _traffic_month(month: str, url: str, cells: set[str]) -> None:
    part = _parts_dir(cells) / f"{month}.csv"
    if part.exists():
        return
    buf, malformed = io.StringIO(), 0
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=params.get("fetch.http_timeout_s")) as r:
        for raw in r:
            line = raw.decode("utf-8-sig")
            parts = [f.strip().strip('"') for f in line.strip().split(",")]
            if len(parts) == IBB_CSV_FIELDS and parts[IBB_GEOHASH_COL] in cells:
                buf.write(",".join([parts[0]] + parts[IBB_GEOHASH_COL:]) + "\n")
            elif len(parts) != IBB_CSV_FIELDS and any(c in line for c in cells):
                malformed += 1
    if malformed:                     # lines of a wanted cell that do not parse are reported, not dropped silently
        print(f"  {month}: warning: {malformed} malformed lines for the wanted cells were skipped", flush=True)
    _write_atomic(part, buf.getvalue())
    print(f"  {month}: {buf.getvalue().count(NEWLINE)} rows", flush=True)


def fetch_traffic() -> None:
    cells = set(params.get("ml.traffic_cells").values())
    parts = _parts_dir(cells)
    res = _get_json(params.get("traffic.ckan_package"))["result"]["resources"]
    urls = {}
    for m in _months():
        found = [r["url"] for r in res if r["url"].endswith(f"traffic_density_{m}.csv")]
        if not found:
            raise RuntimeError(f"no İBB traffic file for {m} in the data-set listing")
        urls[m] = found[0]
    parts.mkdir(parents=True, exist_ok=True)
    for attempt in range(params.get("ml.traffic_attempts")):
        todo = {m: u for m, u in urls.items() if not (parts / f"{m}.csv").exists()}
        if not todo:
            break
        with ThreadPoolExecutor(params.get("ml.traffic_parallel_downloads")) as ex:
            futures = {m: ex.submit(_traffic_month, m, u, cells) for m, u in todo.items()}
        for m, f in futures.items():
            if f.exception() is not None:
                print(f"  attempt {attempt + 1}: {m} failed: {type(f.exception()).__name__}: {f.exception()}",
                      flush=True)
    missing = [m for m in urls if not (parts / f"{m}.csv").exists()]
    if missing:
        raise RuntimeError(f"traffic months not downloaded: {missing}; run again to resume")
    _write_atomic(TRAFFIC, TRAFFIC_HEADER + "".join((parts / f"{m}.csv").read_text(encoding="utf-8") for m in urls))


JOBS = {HOLIDAYS_2023: fetch_holidays_2023, ERA5: fetch_era5, AQ: fetch_aq, TRAFFIC: fetch_traffic,
        ERA5_2025: lambda: fetch_era5(span_2025(), ERA5_2025), AQ_2025: lambda: fetch_aq(span_2025(), AQ_2025)}


# --- loaders ----------------------------------------------------------------------------------------------
def load_aq(path: Path = AQ) -> pd.DataFrame:
    """Hourly concentrations indexed by local time (Europe/Istanbul, fixed UTC+3)."""
    return pd.read_csv(path, parse_dates=["time"]).set_index("time")


def load_era5(path: Path = ERA5) -> pd.DataFrame:
    h = json.loads(path.read_text(encoding="utf-8"))["hourly"]
    return pd.DataFrame(h).assign(time=lambda d: pd.to_datetime(d["time"])).set_index("time")


def era5_grid_point() -> dict:
    """Coordinates of the ERA5 grid cell Open-Meteo actually used (not the requested station point)."""
    d = json.loads(ERA5.read_text(encoding="utf-8"))
    return {k: d[k] for k in ("latitude", "longitude", "elevation", "timezone", "utc_offset_seconds")}


def load_traffic() -> pd.DataFrame:
    """Wide hourly table: <cell>_vehicles and <cell>_speed for every cell in ml.traffic_cells."""
    df = pd.read_csv(TRAFFIC, parse_dates=["DATE_TIME"])
    names = {v: k for k, v in params.get("ml.traffic_cells").items()}
    df["cell"] = df["GEOHASH"].map(names)
    df = df.groupby(["DATE_TIME", "cell"]).agg(vehicles=("NUMBER_OF_VEHICLES", "sum"),
                                               speed=("AVERAGE_SPEED", "mean")).unstack("cell")
    df.columns = [f"{cell}_{var}" for var, cell in df.columns]
    return df.rename_axis("time")


def load_holidays() -> pd.DataFrame:
    rows = [h for f in HOLIDAY_FILES for h in json.loads(f.read_text(encoding="utf-8"))]
    return pd.DataFrame(rows).assign(date=lambda d: pd.to_datetime(d["date"]))[["date", "name", "localName"]]


def main(force: bool = False) -> None:
    if force:
        shutil.rmtree(TRAFFIC_PARTS, ignore_errors=True)
    for path, job in JOBS.items():
        if path.exists() and not force:
            print(f"cached: {path.relative_to(ROOT)}")
            continue
        print(f"fetching: {path.relative_to(ROOT)}", flush=True)
        job()


if __name__ == "__main__":
    main(force="--force" in sys.argv)
