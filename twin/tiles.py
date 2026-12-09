"""Caches OpenStreetMap tiles and stitches them into one image (Web Mercator)."""
from __future__ import annotations

import io as _io
import math
import time
import urllib.request

import numpy as np

from twin import params
from twin.fetch import RAW, UA

TILE_PX = 256
LON_SPAN, LON_OFFSET = 360.0, 180.0
TILE_DIR = RAW / "tiles"


def _xy(lat: float, lon: float, z: int) -> tuple[float, float]:
    n = 2 ** z
    x = (lon + LON_OFFSET) / LON_SPAN * n
    y = (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return x, y


def mercator(lat, lon) -> tuple[np.ndarray, np.ndarray]:
    """Tile coordinates (fractional, at the zoom level) — used as plotting axes."""
    z = params.get("video.tile_zoom")
    lat, lon = np.atleast_1d(lat), np.atleast_1d(lon)
    xs, ys = zip(*(_xy(a, b, z) for a, b in zip(lat, lon)))
    return np.array(xs), np.array(ys)


def fetch() -> None:
    z, b = params.get("video.tile_zoom"), params.get("video.bbox")
    x0, y0 = (int(v) for v in _xy(b["north"], b["west"], z))
    x1, y1 = (int(v) for v in _xy(b["south"], b["east"], z))
    TILE_DIR.mkdir(parents=True, exist_ok=True)
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            path = TILE_DIR / f"{z}_{x}_{y}.png"
            if path.exists():
                continue
            url = params.get("video.tile_url").format(z=z, x=x, y=y)
            req = urllib.request.Request(url, headers=UA)
            path.write_bytes(urllib.request.urlopen(req, timeout=params.get("fetch.http_timeout_s")).read())
            time.sleep(params.get("events.scrape_delay_s"))


def mosaic() -> tuple[np.ndarray, tuple[float, float, float, float]]:
    """(image, extent=[x_left, x_right, y_bottom, y_top]) in tile coordinates.

    Tiles are not distributed with the repository (the OSMF Tile Usage Policy forbids distributing tile archives);
    missing tiles are downloaded once on this machine and kept in the local cache (data/raw/tiles/, not in git)."""
    from PIL import Image
    fetch()
    z, b = params.get("video.tile_zoom"), params.get("video.bbox")
    x0, y0 = (int(v) for v in _xy(b["north"], b["west"], z))
    x1, y1 = (int(v) for v in _xy(b["south"], b["east"], z))
    img = Image.new("RGB", ((x1 - x0 + 1) * TILE_PX, (y1 - y0 + 1) * TILE_PX))
    for x in range(x0, x1 + 1):
        for y in range(y0, y1 + 1):
            tile = Image.open(_io.BytesIO((TILE_DIR / f"{z}_{x}_{y}.png").read_bytes())).convert("RGB")
            img.paste(tile, ((x - x0) * TILE_PX, (y - y0) * TILE_PX))
    return np.asarray(img), (x0, x1 + 1, y1 + 1, y0)
