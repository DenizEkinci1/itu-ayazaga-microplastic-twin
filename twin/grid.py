"""Time grid: hourly internal resolution and 4-hour output blocks."""
from __future__ import annotations

import pandas as pd

from twin import params


def hourly_index() -> pd.DatetimeIndex:
    tz = params.get("meta.timezone")
    parts = [
        pd.date_range(f"{p['start']} 00:00", f"{p['end']} 23:00", freq="h", tz=tz)
        for p in params.get("meta.periods")
    ]
    idx = parts[0]
    for part in parts[1:]:
        idx = idx.append(part)
    idx.name = "timestamp"
    return idx


def period_of(idx: pd.DatetimeIndex) -> pd.Series:
    out = pd.Series(index=idx, dtype="object", name="period")
    for p in params.get("meta.periods"):
        mask = (idx.normalize() >= pd.Timestamp(p["start"], tz=idx.tz)) & (
            idx.normalize() <= pd.Timestamp(p["end"], tz=idx.tz)
        )
        out[mask] = p["name"]
    return out


def block_start(idx: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return idx.floor(f"{params.get('meta.block_hours')}h")


def days() -> pd.DatetimeIndex:
    return hourly_index().normalize().unique()
