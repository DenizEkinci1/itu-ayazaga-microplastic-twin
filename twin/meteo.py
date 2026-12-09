"""Point meteorology: real Open-Meteo 2025 hourly data + elevation, canopy and water corrections."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from twin import grid, params
from twin.fetch import METEO

RH_MAX = 100.0


def grid_hourly() -> tuple[pd.DataFrame, float]:
    raw = json.loads(METEO.read_text(encoding="utf-8"))
    if raw["timezone"] != params.get("meta.timezone"):
        raise ValueError(f"Unexpected Open-Meteo time zone: {raw['timezone']}")
    h = raw["hourly"]
    idx = pd.DatetimeIndex(pd.to_datetime(h.pop("time"))).tz_localize(params.get("meta.timezone"))
    df = pd.DataFrame(h, index=idx)
    want = grid.hourly_index()
    missing = want.difference(df.index)
    if len(missing):
        raise ValueError(f"Missing meteorology hours: {len(missing)}")
    df = df.loc[want]
    if df.isna().any().any():
        raise ValueError("The meteorology contains empty values")
    return df, float(raw["elevation"])


def _doy(mmdd: str, year: int) -> int:
    return pd.Timestamp(f"{year}-{mmdd}").dayofyear


def leaf_index(idx: pd.DatetimeIndex) -> np.ndarray:
    """0 = leafless, 1 = full leaf; linear transitions."""
    y = idx.year[0]
    a, b = _doy(params.get("phenology.leafout_start"), y), _doy(params.get("phenology.leafout_full"), y)
    c, d = _doy(params.get("phenology.senescence_start"), y), _doy(params.get("phenology.leafoff_complete"), y)
    doy = idx.dayofyear.to_numpy()
    return np.interp(doy, [a, b, c, d], [0.0, 1.0, 1.0, 0.0])


def point_hourly(pts: pd.DataFrame) -> pd.DataFrame:
    g, grid_elev = grid_hourly()
    leaf = leaf_index(g.index)
    r_off, r_on = params.get("meteo.canopy_wind_reduction_leafoff"), params.get("meteo.canopy_wind_reduction_leafon")
    reduction = r_off + (r_on - r_off) * leaf
    daily_mean_t = g["temperature_2m"].groupby(g.index.normalize()).transform("mean")
    frames = []
    for pid, p in pts.iterrows():
        f = pd.DataFrame(index=g.index)
        f["point_id"] = pid
        f["temperature_grid"] = g["temperature_2m"]
        t = g["temperature_2m"] - params.get("meteo.lapse_rate") * (p.elevation_m - grid_elev)
        if p.is_water:
            dm = daily_mean_t - params.get("meteo.lapse_rate") * (p.elevation_m - grid_elev)
            t = dm + (t - dm) * (1 - params.get("meteo.pond_temp_damping"))
        f["temperature_c"] = t
        f["relative_humidity"] = np.minimum(
            g["relative_humidity_2m"] + (params.get("meteo.pond_rh_offset") if p.is_water else 0.0), RH_MAX)
        f["precipitation_mm"] = g["precipitation"]
        f["surface_pressure_hpa"] = g["surface_pressure"]
        f["boundary_layer_height_m"] = g["boundary_layer_height"]
        f["wind_speed_grid"] = g["wind_speed_10m"]
        f["leaf_index"] = leaf
        f["canopy_factor"] = 1 - p.canopy_cover * reduction
        f["wind_speed_ms"] = np.maximum(g["wind_speed_10m"] * p.wind_exposure * f["canopy_factor"],
                                        params.get("meteo.wind_speed_min"))
        f["wind_direction_deg"] = g["wind_direction_10m"]
        frames.append(f)
    return pd.concat(frames)


def to_blocks(h: pd.DataFrame) -> pd.DataFrame:
    h = h.copy()
    h["block_start"] = grid.block_start(h.index)
    rad = np.radians(h["wind_direction_deg"])
    h["_u"], h["_v"] = h["wind_speed_ms"] * np.sin(rad), h["wind_speed_ms"] * np.cos(rad)
    mean_cols = ["temperature_c", "temperature_grid", "relative_humidity", "surface_pressure_hpa",
                 "boundary_layer_height_m", "wind_speed_grid", "wind_speed_ms", "leaf_index", "canopy_factor", "_u", "_v"]
    agg = {c: "mean" for c in mean_cols} | {"precipitation_mm": "sum"}
    b = h.groupby(["block_start", "point_id"]).agg(agg)
    b["wind_direction_deg"] = (np.degrees(np.arctan2(b["_u"], b["_v"])) + 360) % 360
    return b.drop(columns=["_u", "_v"]).reset_index()
