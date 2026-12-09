"""The 9 sampling points: coordinates, elevation (Copernicus DEM) and coefficients."""
from __future__ import annotations

import json
import math

import pandas as pd

from twin import params
from twin.fetch import ELEVATION

EARTH_RADIUS_M = 6_371_000
GEOHASH_ALPHABET = "0123456789bcdefghjkmnpqrstuvwxyz"
GEOHASH_BITS = 5
LAT_RANGE, LON_RANGE = (-90.0, 90.0), (-180.0, 180.0)


def table() -> pd.DataFrame:
    df = pd.DataFrame(params.get("points"))
    elev = json.loads(ELEVATION.read_text(encoding="utf-8"))
    df["elevation_m"] = df["id"].map(dict(zip(elev["point_ids"], elev["elevation"])))
    if df["elevation_m"].isna().any():
        raise ValueError("The elevation cache does not match the points; run uv run python -m twin.fetch --force")
    return df.rename(columns={"id": "point_id"}).set_index("point_id")


def haversine_m(lat1, lon1, lat2, lon2) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lon2 - lon1)
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_RADIUS_M * math.asin(math.sqrt(h))


def nearest(lat: float, lon: float, pts: pd.DataFrame) -> tuple[int, float]:
    d = {pid: haversine_m(lat, lon, r.lat, r.lon) for pid, r in pts.iterrows()}
    pid = min(d, key=d.get)
    return pid, d[pid]


def geohash(lat: float, lon: float, precision: int) -> str:
    """Standard geohash (the İBB traffic data uses 6 characters)."""
    lat_rng, lon_rng, out, even = list(LAT_RANGE), list(LON_RANGE), "", True
    while len(out) < precision:
        ch = 0
        for _ in range(GEOHASH_BITS):
            rng, val = (lon_rng, lon) if even else (lat_rng, lat)
            mid = (rng[0] + rng[1]) / 2
            ch = ch * 2 + (val > mid)
            rng[0 if val > mid else 1] = mid
            even = not even
        out += GEOHASH_ALPHABET[ch]
    return out
