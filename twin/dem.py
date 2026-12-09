"""Campus elevation grid (Copernicus DEM GLO-90, Open-Meteo Elevation API) — cached."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse

import numpy as np

from twin import params
from twin.fetch import RAW, _get

DEM = RAW / "dem_grid.json"
PARTIAL = RAW / "dem_grid.partial.json"
TOO_MANY_REQUESTS = 429


def _get_retry(url: str) -> bytes:
    for _ in range(params.get("flow3d.dem_retries")):
        try:
            return _get(url)
        except urllib.error.HTTPError as exc:
            if exc.code != TOO_MANY_REQUESTS:
                raise
            time.sleep(params.get("flow3d.dem_retry_wait_s"))
    return _get(url)


def axes() -> tuple[np.ndarray, np.ndarray]:
    b = params.get("video.bbox")
    nx, ny = params.get("flow3d.dem_grid")
    return np.linspace(b["west"], b["east"], nx), np.linspace(b["south"], b["north"], ny)


def fetch() -> None:
    if DEM.exists():
        return
    lons, lats = axes()
    LON, LAT = np.meshgrid(lons, lats)
    flat = list(zip(LAT.ravel(), LON.ravel()))
    step = params.get("flow3d.dem_batch")
    elev = json.loads(PARTIAL.read_text()) if PARTIAL.exists() else []
    for i in range(len(elev), len(flat), step):
        chunk = flat[i:i + step]
        q = urllib.parse.urlencode({"latitude": ",".join(f"{a:.6f}" for a, _ in chunk),
                                    "longitude": ",".join(f"{b:.6f}" for _, b in chunk)})
        elev += json.loads(_get_retry(f"{params.get('flow3d.dem_api')}?{q}"))["elevation"]
        PARTIAL.write_text(json.dumps(elev))
        time.sleep(params.get("flow3d.dem_delay_s"))
    DEM.write_text(json.dumps({"lons": lons.tolist(), "lats": lats.tolist(),
                               "elevation": np.array(elev).reshape(LAT.shape).tolist(),
                               "source": "Open-Meteo Elevation API (Copernicus DEM GLO-90)"}), encoding="utf-8")
    PARTIAL.unlink(missing_ok=True)


def load() -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    d = json.loads(DEM.read_text(encoding="utf-8"))
    return np.array(d["lons"]), np.array(d["lats"]), np.array(d["elevation"])
