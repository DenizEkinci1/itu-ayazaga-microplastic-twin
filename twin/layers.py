"""Spatial layers of the field model: ≈25 m grid over video.bbox.

Layers: main-road network (equivalent length relative to the main-road flow), on-campus roads, stop-and-go zones,
canopy, pond, building morphology (λp, λf, H), human activity, elevation and terrain speed-up.
Inputs: data/raw/osm_layers.json (Overpass), building GeoJSON, campus boundary, DEM, OSM tiles.
The result is cached in data/cache/layers.npz together with a digest (sha256) of the inputs.

Usage: uv run python -m twin.layers  →  builds the cache and prints a layer summary
"""
from __future__ import annotations

import hashlib
import json
import math
import os
from dataclasses import dataclass, fields

import numpy as np
from matplotlib.path import Path as PolyPath

from twin import buildings, params
from twin.fetch import RAW
from twin.params import ROOT

CACHE = ROOT / "data" / "cache" / "layers.npz"
OSM = RAW / "osm_layers.json"
SAMPLE_STEP_M = 2.5                     # road-line sampling step (1/10 of the cell size)
SUBCELL = 5                             # sub-samples per cell side for area fractions
SUB_AXES = (1, 3)                       # sub-sample axes of the (ny, sub, nx, sub) array
STOPGO_NODES = {"traffic_signals", "give_way", "stop", "bus_stop", "bump", "rumble_strip"}
CAMPUS_ROAD_CLASSES = {"service", "residential", "living_street", "unclassified"}
HALF = 0.5                              # cell centre and the ½ of the Macdonald equation (structural)
M_PER_KM = 1000
EPS = 1e-9                              # guard against division by zero / grid edges
M_PER_DEG_LAT, M_PER_DEG_LON_EQ = buildings.M_PER_DEG_LAT, buildings.M_PER_DEG_LON_EQ


@dataclass
class Layers:
    x: np.ndarray             # cell centres, m (from the western edge)
    y: np.ndarray             # cell centres, m (from the southern edge)
    lon: np.ndarray
    lat: np.ndarray
    road_main: np.ndarray     # road length in the cell × (flow share relative to the main road), m
    road_campus: np.ndarray   # on-campus road length, m
    stopgo: np.ndarray        # stop-and-go zone (0/1)
    canopy: np.ndarray        # tree-cover fraction [0, 1]
    pond: np.ndarray          # water-surface fraction [0, 1]
    footprint: np.ndarray     # building footprint fraction in the cell [0, 1]
    lambda_p: np.ndarray      # building footprint fraction in the window
    lambda_f: np.ndarray      # frontal area index in the window (isotropic)
    height: np.ndarray        # area-weighted building height in the window, m
    activity: np.ndarray      # human-activity weight (sums to 1)
    elevation: np.ndarray     # m
    speedup: np.ndarray       # terrain wind speed-up (same as flow3d)
    in_campus: np.ndarray     # 0/1

    @property
    def cell(self) -> float:
        return float(self.x[1] - self.x[0])

    @property
    def shape(self) -> tuple[int, int]:
        return self.road_main.shape

    def to_xy(self, lat, lon) -> tuple[np.ndarray, np.ndarray]:
        lat0 = math.radians(float(self.lat.mean()))
        w, s = self.lon[0] - self._half_deg_lon(), self.lat[0] - self._half_deg_lat()
        return ((np.asarray(lon) - w) * M_PER_DEG_LON_EQ * math.cos(lat0),
                (np.asarray(lat) - s) * M_PER_DEG_LAT)

    def _half_deg_lon(self) -> float:
        return (self.lon[1] - self.lon[0]) / 2

    def _half_deg_lat(self) -> float:
        return (self.lat[1] - self.lat[0]) / 2

    def sample(self, grid: np.ndarray, x, y) -> np.ndarray:
        """Bilinear sampling between cell centres."""
        fx = np.clip((np.asarray(x) - self.x[0]) / self.cell, 0, len(self.x) - 1 - EPS)
        fy = np.clip((np.asarray(y) - self.y[0]) / self.cell, 0, len(self.y) - 1 - EPS)
        i, j = fx.astype(int), fy.astype(int)
        tx, ty = fx - i, fy - j
        return (grid[j, i] * (1 - tx) * (1 - ty) + grid[j, i + 1] * tx * (1 - ty)
                + grid[j + 1, i] * (1 - tx) * ty + grid[j + 1, i + 1] * tx * ty)


# --- grid ------------------------------------------------------------------------------------
def _frame() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, float]:
    b = params.get("video.bbox")
    cell = params.get("field.grid_cell_m")
    lat0 = math.radians((b["south"] + b["north"]) / 2)
    kx = M_PER_DEG_LON_EQ * math.cos(lat0)
    nx = int(round((b["east"] - b["west"]) * kx / cell))
    ny = int(round((b["north"] - b["south"]) * M_PER_DEG_LAT / cell))
    x = (np.arange(nx) + HALF) * cell
    y = (np.arange(ny) + HALF) * cell
    return x, y, b["west"] + x / kx, b["south"] + y / M_PER_DEG_LAT, kx


def _xy(lon, lat, kx: float) -> tuple[np.ndarray, np.ndarray]:
    b = params.get("video.bbox")
    return (np.asarray(lon) - b["west"]) * kx, (np.asarray(lat) - b["south"]) * M_PER_DEG_LAT


def _accumulate(shape, cell: float, x: np.ndarray, y: np.ndarray, w: np.ndarray) -> np.ndarray:
    out = np.zeros(shape)
    i, j = np.floor(x / cell).astype(int), np.floor(y / cell).astype(int)
    ok = (i >= 0) & (i < shape[1]) & (j >= 0) & (j < shape[0])
    np.add.at(out, (j[ok], i[ok]), w[ok])
    return out


def _box_sum(a: np.ndarray, k: int) -> np.ndarray:
    """k×k window sum (zero-padded, k odd)."""
    r = k // 2
    pad = np.pad(a, r)
    cs = np.pad(pad.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    return cs[k:, k:] - cs[:-k, k:] - cs[k:, :-k] + cs[:-k, :-k]


def _subpoints(x: np.ndarray, y: np.ndarray, cell: float) -> tuple[np.ndarray, np.ndarray]:
    off = (np.arange(SUBCELL) + HALF) / SUBCELL * cell - cell / 2
    sx = (x[:, None] + off[None, :]).ravel()
    sy = (y[:, None] + off[None, :]).ravel()
    return np.meshgrid(sx, sy)


def _area_fraction(polys: list[np.ndarray], x, y, cell: float, weights=None) -> np.ndarray:
    """Cell area fraction of polygons (by sub-sampling); with weights, the largest weight at each sub-point × fraction."""
    SX, SY = _subpoints(x, y, cell)
    pts = np.c_[SX.ravel(), SY.ravel()]
    hit = np.zeros(SX.size)
    for k, poly in enumerate(polys):
        lo, hi = poly.min(0), poly.max(0)
        box = np.flatnonzero((pts[:, 0] >= lo[0]) & (pts[:, 0] <= hi[0]) & (pts[:, 1] >= lo[1]) & (pts[:, 1] <= hi[1]))
        if box.size:
            inside = PolyPath(poly).contains_points(pts[box])
            idx = box[inside]                       # overlapping parts (building:part) are counted once
            hit[idx] = np.maximum(hit[idx], 1.0 if weights is None else weights[k])
    return hit.reshape(len(y), SUBCELL, len(x), SUBCELL).mean(axis=SUB_AXES)


# --- layers --------------------------------------------------------------------------------------
def _roads(osm: list[dict], shape, cell: float, kx: float, campus: PolyPath):
    share = params.get("field.tyre.main_road_share_by_class")
    main, camp = np.zeros(shape), np.zeros(shape)
    for e in osm:
        cls = e.get("tags", {}).get("highway")
        if e["type"] != "way" or cls not in share:
            continue
        g = e["geometry"]
        x, y = _xy([p["lon"] for p in g], [p["lat"] for p in g], kx)
        seg = np.hypot(np.diff(x), np.diff(y))
        n = np.maximum(np.ceil(seg / SAMPLE_STEP_M).astype(int), 1)
        t = np.concatenate([(np.arange(k) + HALF) / k for k in n])
        s = np.repeat(np.arange(len(seg)), n)
        px, py = x[s] + t * np.diff(x)[s], y[s] + t * np.diff(y)[s]
        w = np.repeat(seg / n, n)
        in_c = campus.contains_points(np.c_[px, py]) & (cls in CAMPUS_ROAD_CLASSES)
        oneway = params.get("field.tyre.oneway_share") if e["tags"].get("oneway") == "yes" else 1.0
        main += _accumulate(shape, cell, px[~in_c], py[~in_c], w[~in_c] * share[cls] * oneway)
        camp += _accumulate(shape, cell, px[in_c], py[in_c], w[in_c])
    return main, camp


def _stopgo(osm: list[dict], X, Y, kx: float) -> np.ndarray:
    nodes = [e for e in osm if e["type"] == "node"
             and (e["tags"].get("highway") in STOPGO_NODES or e["tags"].get("traffic_calming") in STOPGO_NODES)]
    nx, ny = _xy([n["lon"] for n in nodes], [n["lat"] for n in nodes], kx)
    r = params.get("field.stop_go.radius_m")
    d2 = (X[..., None] - nx) ** 2 + (Y[..., None] - ny) ** 2
    return (d2.min(-1) <= r * r).astype(float)


def _water(osm: list[dict], x, y, cell: float, kx: float) -> np.ndarray:
    polys = []
    for e in osm:
        if e["type"] == "way" and e.get("tags", {}).get("natural") == "water":
            g = e["geometry"]
            polys.append(np.c_[_xy([p["lon"] for p in g], [p["lat"] for p in g], kx)])
    return _area_fraction(polys, x, y, cell)


def _morphology(x, y, cell: float, kx: float, X, Y):
    b = buildings.load()
    polys = [np.c_[_xy(r[:, 0], r[:, 1], kx)] for r in buildings.rings(b)]
    h = b["height_m"].to_numpy(float)
    foot = _area_fraction(polys, x, y, cell)
    foot_h = _area_fraction(polys, x, y, cell, weights=h)
    k = int(round(params.get("field.morphology.window_m") / cell)) | 1
    win = _box_sum(np.ones_like(foot), k)
    area = _box_sum(foot, k)
    lambda_p = np.clip(area / win, 0, 1)             # guard against floating-point overshoot
    height = np.where(area > 0, _box_sum(foot_h, k) / np.where(area > 0, area, 1.0), 0.0)
    # frontal area √A·h is spread evenly over the footprint (h/√A per footprint area) → λf is defined in the same cells as λp
    frontal_per_area = h / np.sqrt(np.maximum(b["footprint_m2"].to_numpy(float), 1.0))
    lambda_f = np.maximum(_box_sum(_area_fraction(polys, x, y, cell, weights=frontal_per_area), k) / win, 0)
    campus_foot = _area_fraction([p for p, c in zip(polys, b["in_campus"]) if c], x, y, cell)
    return foot, lambda_p, lambda_f, height, _box_sum(campus_foot, k) / win


def _activity(campus_density: np.ndarray, in_campus: np.ndarray, X, Y, kx: float) -> np.ndarray:
    pts = params.get("points")
    r = params.get("field.people.blob_radius_m")
    px, py = _xy([p["lon"] for p in pts], [p["lat"] for p in pts], kx)
    coef = np.array([p["coef_people"] for p in pts])
    blobs = (coef * np.exp(-((X[..., None] - px) ** 2 + (Y[..., None] - py) ** 2) / (2 * r * r))).sum(-1)
    a = campus_density * (1 + blobs) * in_campus
    return a / a.sum()


def _terrain(X, Y):
    from twin.flow3d import Terrain
    t = Terrain()
    b = params.get("video.bbox")
    lon = b["west"] + X / (M_PER_DEG_LON_EQ * math.cos(math.radians(t.lat0)))
    lat = b["south"] + Y / M_PER_DEG_LAT
    tx, ty = t.to_xy(lat, lon)
    return t.sample(t.h, tx, ty), t.sample(t.speedup, tx, ty), np.clip(t.sample(t.canopy, tx, ty), 0, 1)


def _inputs_key() -> str:
    """Digest of every input that determines the layers: raw data, OSM tiles, params and the building modules."""
    h = hashlib.sha256()
    code = [ROOT / "twin" / f"{m}.py" for m in ("layers", "flow3d", "buildings", "dem", "tiles", "fetch")]
    for f in (OSM, ROOT / params.get("buildings.source_file"), ROOT / params.get("buildings.campus_boundary_file"),
              RAW / "dem_grid.json", ROOT / "params.yaml", *code, *sorted((RAW / "tiles").rglob("*.png"))):
        h.update(str(f.relative_to(ROOT)).encode())
        h.update(f.read_bytes())
    return h.hexdigest()


def build() -> Layers:
    x, y, lon, lat, kx = _frame()
    cell = float(x[1] - x[0])
    X, Y = np.meshgrid(x, y)
    osm = json.loads(OSM.read_text(encoding="utf-8"))["elements"]
    ring = buildings.campus_ring()
    campus = PolyPath(np.c_[_xy(ring[:, 0], ring[:, 1], kx)])
    in_campus = campus.contains_points(np.c_[X.ravel(), Y.ravel()]).reshape(X.shape).astype(float)
    road_main, road_campus = _roads(osm, X.shape, cell, kx, campus)
    foot, lambda_p, lambda_f, height, campus_density = _morphology(x, y, cell, kx, X, Y)
    elevation, speedup, canopy = _terrain(X, Y)
    pond = _water(osm, x, y, cell, kx)
    return Layers(x=x, y=y, lon=lon, lat=lat, road_main=road_main, road_campus=road_campus,
                  stopgo=_stopgo(osm, X, Y, kx), canopy=canopy * (1 - pond), pond=pond, footprint=foot,
                  lambda_p=lambda_p, lambda_f=lambda_f, height=height,
                  activity=_activity(campus_density, in_campus, X, Y, kx),
                  elevation=elevation, speedup=speedup, in_campus=in_campus)


def load(rebuild: bool = False) -> Layers:
    """Loads from the cache; rebuilds when the inputs changed."""
    key = _inputs_key()
    if CACHE.exists() and not rebuild:
        try:
            with np.load(CACHE) as z:
                if str(z["key"]) == key:
                    return Layers(**{f.name: z[f.name] for f in fields(Layers)})
        except Exception:                                            # the cache is derived: any unreadable file
            pass                                                     # (empty, truncated, corrupt, old format) is rebuilt
    lay = build()
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CACHE.with_name(f"{CACHE.stem}.{os.getpid()}.tmp.npz")     # atomic write: a partial file is never read
    np.savez_compressed(tmp, key=key, **{f.name: getattr(lay, f.name) for f in fields(Layers)})
    os.replace(tmp, CACHE)
    return lay


# --- morphology → local wind ratio ---------------------------------------------------------------
def displacement_roughness(lay: Layers, density_scale: float = 1.0) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Macdonald 1998: d/H = 1 + (λp − 1)·α^(−λp); z0/H = (1 − d/H)·exp{−[½·β·C_D·λf/κ²·(1 − d/H)]^(−½)}.
    In cells without buildings d = 0 and z0 = ground (open/canopy mix). Returns: d, z0, scaled λp."""
    m = params.get("field.morphology.macdonald")
    kappa = params.get("field.morphology.von_karman")
    z0m = params.get("flow3d.z0_m")
    lp = np.clip(lay.lambda_p * density_scale, 0, params.get("field.morphology.lambda_p_max"))
    lf = np.maximum(lay.lambda_f * density_scale, EPS)
    H = lay.height
    z0g = z0m["open"] * (1 - lay.canopy) + z0m["canopy"] * lay.canopy
    d = H * (1 + (lp - 1) * m["alpha"] ** (-lp))
    one_minus = np.maximum(1 - np.where(H > 0, d / np.where(H > 0, H, 1), 0), EPS)
    z0 = H * one_minus * np.exp(-(HALF * m["beta"] * m["drag"] * lf / kappa ** 2 * one_minus) ** -HALF)
    return d, np.maximum(z0, z0g), lp


def _log_wind(z, d, z0):
    """Log profile per unit u*/κ (bounded by z − d ≥ e·z0)."""
    return np.log(np.maximum(z - d, z0 * np.e) / z0)


def wind_ratio(lay: Layers, density_scale: float = 1.0) -> np.ndarray:
    """Local wind at receptor height / open-terrain wind (for the same U10).

    u* is matched to the open-terrain profile at the blending height (max(z_b, 2H)). In building cells (H > z_r)
    the Macdonald 2000 exponential canopy profile is used: U(z_r) = U_H·exp(a·λf·(z_r/H − 1)), U_H = u*/κ·ln((H − d)/z0).
    In sparse building cover the local wind cannot exceed the ground log profile (min). Terrain speed-up is applied.
    """
    z0m = params.get("flow3d.z0_m")
    z0o = z0m["open"]
    zr = params.get("field.receptor_height_m")
    d, z0, lp = displacement_roughness(lay, density_scale)
    lf = lay.lambda_f * density_scale
    H = lay.height
    zb = np.maximum(params.get("field.morphology.blending_height_m"), 2 * H)
    u_star = np.log(zb / z0o) / np.log((zb - d) / z0)          # in units of the open-terrain u*
    z0g = z0m["open"] * (1 - lay.canopy) + z0m["canopy"] * lay.canopy
    ground = np.log(zb / z0o) / np.log(zb / z0g) * _log_wind(zr, 0.0, z0g)
    u_h = u_star * _log_wind(H, d, z0)
    att = params.get("field.morphology.canopy_attenuation") * lf * (zr / np.where(H > 0, H, 1) - 1)
    canopy = np.where(H > zr, u_h * np.exp(att), u_star * _log_wind(zr, d, z0))
    local = np.minimum(canopy, ground)
    ratio = local / _log_wind(zr, 0.0, z0o) * lay.speedup
    return np.maximum(ratio, params.get("field.morphology.min_ratio"))


def main() -> None:
    lay = load(rebuild=True)
    ratio = wind_ratio(lay)
    print(f"grid {lay.shape[1]}×{lay.shape[0]} cells, {lay.cell:.1f} m")
    print(f"main-road equivalent length {lay.road_main.sum() / M_PER_KM:.1f} km, campus roads {lay.road_campus.sum() / M_PER_KM:.1f} km")
    print(f"stop-and-go cells {int(lay.stopgo.sum())}, pond cells (≥50%) {int((lay.pond >= HALF).sum())}")
    print(f"λp max {lay.lambda_p.max():.2f}, λf max {lay.lambda_f.max():.2f}, H max {lay.height.max():.0f} m")
    print(f"wind ratio {ratio.min():.2f}–{ratio.max():.2f}, campus cells {int(lay.in_campus.sum())}")


if __name__ == "__main__":
    main()
