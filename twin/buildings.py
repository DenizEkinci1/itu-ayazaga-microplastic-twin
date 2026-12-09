"""Building layer: building table with heights from the user's OSM export (GeoJSON)."""
from __future__ import annotations

import json
import math

import numpy as np
import pandas as pd

from twin import params
from twin.params import ROOT

M_PER_DEG_LAT, M_PER_DEG_LON_EQ = 110_540.0, 111_320.0


def empty() -> pd.DataFrame:
    schema = params.get("buildings.schema")
    return pd.DataFrame({col: pd.Series(dtype=dtype) for col, dtype in schema.items()})


def _num(v) -> float | None:
    try:
        return float(str(v).replace(",", ".").split()[0])
    except (TypeError, ValueError, IndexError):
        return None


def _area_m2(ring: list) -> float:
    lat0 = math.radians(np.mean([c[1] for c in ring]))
    x = np.array([c[0] for c in ring]) * M_PER_DEG_LON_EQ * math.cos(lat0)
    y = np.array([c[1] for c in ring]) * M_PER_DEG_LAT
    return float(abs(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))) / 2)


def height(props: dict) -> tuple[float, int, str]:
    fh = params.get("buildings.floor_height_m")
    levels = _num(props.get("building:levels"))
    roof = _num(props.get("roof:levels")) or 0.0
    h = _num(props.get("height"))
    if h:
        return h, int(round(levels)) if levels else int(round(h / fh)), "OSM height"
    if levels:
        return (levels + roof) * fh, int(round(levels)), "OSM building:levels × floor height"
    kind = props.get("building") or props.get("building:part") or "default"
    d = params.get("buildings.default_levels")
    n = d.get(kind, d["default"])
    return n * fh, n, f"ASSUMPTION: {n} floors for type '{kind}'"


def load(path=None) -> pd.DataFrame:
    path = path or ROOT / params.get("buildings.source_file")
    feats = json.loads(path.read_text(encoding="utf-8"))["features"]
    rows = []
    for f in feats:
        if f["geometry"]["type"] != "Polygon":
            continue
        ring = f["geometry"]["coordinates"][0]
        p = f["properties"]
        h, n, src = height(p)
        rows.append({
            "building_id": p.get("@id"), "name": p.get("name"), "lat": float(np.mean([c[1] for c in ring])),
            "lon": float(np.mean([c[0] for c in ring])), "height_m": h, "floors": n, "footprint_m2": _area_m2(ring),
            "use": p.get("building") or (f"part:{p.get('building:part')}" if p.get("building:part") else None),
            "source": src, "geometry_wkt": "POLYGON((" + ", ".join(f"{c[0]} {c[1]}" for c in ring) + "))",
        })
    df = pd.DataFrame(rows)
    ring = campus_ring()
    df["in_campus"] = [inside(lo, la, ring) for lo, la in zip(df["lon"], df["lat"])]
    return df.astype(params.get("buildings.schema"))


def campus_ring() -> np.ndarray:
    g = json.loads((ROOT / params.get("buildings.campus_boundary_file")).read_text(encoding="utf-8"))["geojson"]
    return np.array(g["coordinates"][0])


def inside(lon: float, lat: float, ring: np.ndarray) -> bool:
    """Point-in-polygon test by ray casting."""
    x, y = ring[:, 0], ring[:, 1]
    x2, y2 = np.roll(x, -1), np.roll(y, -1)
    crosses = ((y > lat) != (y2 > lat)) & (lon < (x2 - x) * (lat - y) / np.where(y2 == y, np.inf, y2 - y) + x)
    return bool(crosses.sum() % 2)


def rings(df: pd.DataFrame) -> list[np.ndarray]:
    """geometry_wkt → outer rings [(lon, lat), ...]."""
    out = []
    for wkt in df["geometry_wkt"]:
        body = wkt[wkt.index("((") + 2:wkt.rindex("))")]
        out.append(np.array([[float(v) for v in pt.split()] for pt in body.split(",")]))
    return out
