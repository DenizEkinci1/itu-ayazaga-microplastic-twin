"""Real hourly inputs for the Maslak model (2023–2024), cached under data/raw/maslak/.

- İBB air-quality web service: hourly concentrations at the İBB Maslak station (PM10, NO2, …).
- Open-Meteo / ERA5: hourly meteorology at the station.
- İBB Hourly Traffic Density Data Set: vehicle count and speed in the station's geohash cell and the Arı Gate cell.
- Nager.Date: public holidays of 2023 (2024 is already cached for the 2025 dataset).

Usage: uv run python -m twin.ml_data [--force]
Monthly traffic files (≈120 MB each) are streamed and filtered; finished months are kept in data/cache/maslak_traffic/
so an interrupted download resumes.
"""
from __future__ import annotations

import io
import json
import sys
import time
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from twin import params
from twin.fetch import HOLIDAYS_2024, IBB_CSV_FIELDS, IBB_GEOHASH_COL, RAW, UA, _get, _save
from twin.params import ROOT

DIR = RAW / "maslak"
AQ = DIR / "ibb_aq_maslak_2023_2024.csv"
ERA5 = DIR / "era5_maslak_2023_2024.json"
TRAFFIC = DIR / "ibb_traffic_maslak_2023_2024.csv"
HOLIDAYS_2023 = DIR / "holidays_2023_TR.json"
HOLIDAY_FILES = (HOLIDAYS_2023, HOLIDAYS_2024)
TRAFFIC_PARTS = ROOT / "data" / "cache" / "maslak_traffic"
NEWLINE = "\n"
AQ_TIME_FORMAT = "%d.%m.%Y %H:%M:%S"
TRAFFIC_HEADER = "DATE_TIME,GEOHASH,MINIMUM_SPEED,MAXIMUM_SPEED,AVERAGE_SPEED,NUMBER_OF_VEHICLES\n"


def _span() -> tuple[pd.Timestamp, pd.Timestamp]:
    return pd.Timestamp(params.get("ml.start")), pd.Timestamp(params.get("ml.end"))


def fetch_aq() -> None:
    """Weekly requests (longer ranges return text instead of JSON); overlapping end hours are de-duplicated."""
    st = params.get("ml.station")
    start, end = _span()
    end = end + pd.Timedelta(days=1)
    step = pd.Timedelta(days=params.get("ml.aq_chunk_days"))
    pollutants = params.get("ml.aq_pollutants")
    rows = []
    t = start
    while t < end:
        t2 = min(t + step, end)
        q = urllib.parse.urlencode({"StationId": st["id"], "StartDate": t.strftime(AQ_TIME_FORMAT),
                                    "EndDate": t2.strftime(AQ_TIME_FORMAT)})
        for rec in json.loads(_get(f"{params.get('ml.aq_api')}?{q}")):
            conc = rec.get("Concentration") or {}
            rows.append({"time": rec["ReadTime"], **{p: conc.get(p) for p in pollutants}})
        time.sleep(params.get("ml.request_pause_s"))
        t = t2
    df = pd.DataFrame(rows)
    df["time"] = pd.to_datetime(df["time"])
    df = df[(df["time"] >= start) & (df["time"] < end)].drop_duplicates("time").sort_values("time")
    DIR.mkdir(parents=True, exist_ok=True)
    df.to_csv(AQ, index=False, date_format="%Y-%m-%dT%H:%M:%S", lineterminator="\n")
    print(f"  {len(df)} hourly records")


def fetch_era5() -> None:
    st = params.get("ml.station")
    start, end = _span()
    q = urllib.parse.urlencode({
        "latitude": st["lat"], "longitude": st["lon"], "start_date": start.date(), "end_date": end.date(),
        "hourly": ",".join(params.get("ml.era5_variables")), "models": params.get("ml.era5_model"),
        "wind_speed_unit": "ms",
        "timezone": params.get("meta.timezone"),
    })
    _save(ERA5, json.loads(_get(f"https://archive-api.open-meteo.com/v1/archive?{q}")))


def fetch_holidays_2023() -> None:
    _save(HOLIDAYS_2023, json.loads(_get(params.get("ml.holidays_source").format(year=_span()[0].year))))


def _months() -> list[str]:
    return [p.strftime("%Y%m") for p in pd.period_range(params.get("ml.traffic_months_from"),
                                                       params.get("ml.traffic_months_to"), freq="M")]


def _traffic_month(month: str, url: str, cells: set[str]) -> None:
    part = TRAFFIC_PARTS / f"{month}.csv"
    if part.exists():
        return
    buf = io.StringIO()
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=params.get("fetch.http_timeout_s")) as r:
        for raw in r:
            parts = raw.decode("utf-8-sig").strip().split(",")
            if len(parts) == IBB_CSV_FIELDS and parts[IBB_GEOHASH_COL] in cells:
                buf.write(",".join([parts[0].strip('"')] + parts[IBB_GEOHASH_COL:]) + "\n")
    tmp = part.with_suffix(".part")
    tmp.write_text(buf.getvalue(), encoding="utf-8")
    tmp.replace(part)
    print(f"  {month}: {buf.getvalue().count(NEWLINE)} rows", flush=True)


def fetch_traffic() -> None:
    cells = set(params.get("ml.traffic_cells").values())
    res = json.loads(_get(params.get("traffic.ckan_package")))["result"]["resources"]
    urls = {m: next(r["url"] for r in res if r["url"].endswith(f"traffic_density_{m}.csv")) for m in _months()}
    TRAFFIC_PARTS.mkdir(parents=True, exist_ok=True)
    for attempt in range(params.get("ml.traffic_attempts")):
        todo = {m: u for m, u in urls.items() if not (TRAFFIC_PARTS / f"{m}.csv").exists()}
        if not todo:
            break
        with ThreadPoolExecutor(params.get("ml.traffic_parallel_downloads")) as ex:
            futures = {m: ex.submit(_traffic_month, m, u, cells) for m, u in todo.items()}
        failed = [m for m, f in futures.items() if f.exception() is not None]
        if failed:
            print(f"  attempt {attempt + 1}: failed {failed}", flush=True)
    missing = [m for m in urls if not (TRAFFIC_PARTS / f"{m}.csv").exists()]
    if missing:
        raise RuntimeError(f"traffic months not downloaded: {missing}; run again to resume")
    DIR.mkdir(parents=True, exist_ok=True)
    with TRAFFIC.open("w", encoding="utf-8") as out:
        out.write(TRAFFIC_HEADER)
        for m in urls:
            out.write((TRAFFIC_PARTS / f"{m}.csv").read_text(encoding="utf-8"))


JOBS = {HOLIDAYS_2023: fetch_holidays_2023, ERA5: fetch_era5, AQ: fetch_aq, TRAFFIC: fetch_traffic}


# --- loaders ----------------------------------------------------------------------------------------------
def load_aq() -> pd.DataFrame:
    """Hourly concentrations indexed by local time (Europe/Istanbul, fixed UTC+3)."""
    return pd.read_csv(AQ, parse_dates=["time"]).set_index("time")


def load_era5() -> pd.DataFrame:
    h = json.loads(ERA5.read_text(encoding="utf-8"))["hourly"]
    return pd.DataFrame(h).assign(time=lambda d: pd.to_datetime(d["time"])).set_index("time")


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
    for path, job in JOBS.items():
        if path.exists() and not force:
            print(f"cached: {path.relative_to(ROOT)}")
            continue
        print(f"fetching: {path.relative_to(ROOT)}", flush=True)
        job()


if __name__ == "__main__":
    main(force="--force" in sys.argv)
