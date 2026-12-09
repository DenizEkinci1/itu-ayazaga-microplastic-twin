"""Writes the tables:
- output/parquet/      : typed primary data (for analysis)
- output/csv/          : standard CSV (comma separator, decimal point, 4 decimals, UTF-8; booleans True/False,
                         ISO 8601 times) — Python/R
- output/csv_excel_tr/ : Turkish-locale Excel CSV (semicolon separator, decimal comma, UTF-8 BOM, dates Excel recognises)
"""
from __future__ import annotations

import pandas as pd

from twin.params import ROOT

OUT = ROOT / "output"
FLOAT_FORMAT = "%.6f"
CSV_FLOAT_FORMAT = "%.4f"                # standard CSV: original format
EXCEL_TIME_FORMAT = "%Y-%m-%d %H:%M"


def _numeric_friendly(df: pd.DataFrame, time_fmt: str | None) -> pd.DataFrame:
    out = df.copy()
    for col in out.columns:
        s = out[col]
        if s.dtype == bool:
            out[col] = s.astype(int)
        elif isinstance(s.dtype, pd.DatetimeTZDtype):
            out[col] = s.map(lambda t: "" if pd.isna(t) else (t.strftime(time_fmt) if time_fmt else t.isoformat()))
        elif pd.api.types.is_datetime64_any_dtype(s):
            out[col] = s.dt.strftime(time_fmt or "%Y-%m-%d")
    return out


def _iso_times(df: pd.DataFrame) -> pd.DataFrame:
    """Standard CSV (original format): only time-zone-aware times are converted to ISO 8601; other columns as they are."""
    out = df.copy()
    for col in out.columns:
        if isinstance(out[col].dtype, pd.DatetimeTZDtype):
            out[col] = out[col].map(lambda t: t.isoformat() if pd.notna(t) else "")
    return out


def write(df: pd.DataFrame, name: str) -> None:
    for sub in ("csv", "parquet", "csv_excel_tr"):
        (OUT / sub).mkdir(parents=True, exist_ok=True)
    df.to_parquet(OUT / "parquet" / f"{name}.parquet", index=False)
    _iso_times(df).to_csv(OUT / "csv" / f"{name}.csv", index=False, float_format=CSV_FLOAT_FORMAT, lineterminator="\n")
    _numeric_friendly(df, EXCEL_TIME_FORMAT).to_csv(OUT / "csv_excel_tr" / f"{name}.csv", index=False, sep=";",
                                                    decimal=",", float_format=FLOAT_FORMAT, encoding="utf-8-sig",
                                                    lineterminator="\r\n")


def read(name: str) -> pd.DataFrame:
    return pd.read_parquet(OUT / "parquet" / f"{name}.parquet")
