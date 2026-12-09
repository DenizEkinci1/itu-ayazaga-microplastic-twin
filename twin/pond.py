"""Microplastic balance of the pond water body (point 8).

dN/dt = dry deposition·A + wet deposition·A + lagged surface runoff − (settling/depth + outflow/V)·N
Mean depth = capacity / area (derived). Each period starts from the steady state of the period-mean inputs.
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from twin import cohort, grid, params

L_PER_M3 = 1000
MM_PER_M = 1000
HOURS_PER_DAY = 24
HOURS_PER_YEAR = 8760


def geometry() -> dict:
    cap, area = params.get("pond.capacity_m3"), params.get("pond.area_m2")
    depth = cap / area
    k = (params.get("pond.settling_m_per_day") / HOURS_PER_DAY / depth
         + params.get("pond.outflow_m3_per_year") / HOURS_PER_YEAR / cap)
    return {"volume_m3": cap, "area_m2": area, "mean_depth_m": depth, "loss_rate_per_h": k}


def hourly(mp_h: pd.DataFrame, pond_id: int) -> pd.DataFrame:
    g = geometry()
    m = mp_h[mp_h["point_id"] == pond_id]
    rain = m["precipitation_mm"]
    lag = params.get("pond.runoff_lag_h")
    runoff_m3 = (rain.shift(lag, fill_value=0.0) / MM_PER_M * params.get("pond.catchment_m2")
                 * params.get("pond.runoff_coefficient"))
    inputs = pd.DataFrame({
        "in_dry": m["dry_dep_flux"] * g["area_m2"],
        "in_wet": m["wet_dep_flux"] * g["area_m2"],
        "in_runoff": runoff_m3 * params.get("pond.runoff_mp_per_l") * L_PER_M3,
    }, index=m.index)
    total_in = inputs.sum(axis=1).to_numpy()
    keep = math.exp(-g["loss_rate_per_h"])
    n = np.zeros(len(m))
    lost = np.zeros(len(m))
    for seg in cohort.segments(m.index):
        prev = total_in[seg].mean() / (1 - keep)   # steady-state start
        for i in range(seg.start, seg.stop):
            lost[i] = prev * (1 - keep)
            prev = prev * keep + total_in[i]
            n[i] = prev
    out = inputs.assign(particles_in_water=n, lost_settle_outflow=lost,
                        water_mp_per_l=n / (g["volume_m3"] * L_PER_M3))
    return out


def to_blocks(h: pd.DataFrame) -> pd.DataFrame:
    h = h.assign(block_start=grid.block_start(h.index))
    b = h.groupby("block_start").agg(water_mp_per_l=("water_mp_per_l", "mean"),
                                     particles_end=("particles_in_water", "last"),
                                     in_dry=("in_dry", "sum"), in_wet=("in_wet", "sum"), in_runoff=("in_runoff", "sum"),
                                     lost_settle_outflow=("lost_settle_outflow", "sum"))
    return b.reset_index()
