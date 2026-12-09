"""Daily calendar: public holidays, holiday eves, İTÜ academic period, prayer times, day type."""
from __future__ import annotations

import json

import pandas as pd

from twin import grid, params
from twin.fetch import HOLIDAYS, PRAYER

# Matched against the Turkish Nager.Date `localName` (source-side text; do not translate).
RELIGIOUS = ("Ramazan", "Kurban")


def _clock(s: str) -> str:
    return s.split(" ")[0]  # "13:13 (+03)" → "13:13"


def prayer_times() -> pd.DataFrame:
    raw = json.loads(PRAYER.read_text(encoding="utf-8"))
    rows = []
    for month in raw.values():
        for d in month:
            tz = d["meta"]["timezone"]
            if tz != params.get("meta.timezone"):
                raise ValueError(f"Unexpected prayer-time time zone: {tz}")
            rows.append({"date": pd.to_datetime(d["date"]["gregorian"]["date"], format="%d-%m-%Y"),
                         "dhuhr": _clock(d["timings"]["Dhuhr"]), "maghrib": _clock(d["timings"]["Maghrib"])})
    return pd.DataFrame(rows).set_index("date")


def academic_period(dates: pd.DatetimeIndex) -> pd.DataFrame:
    out = pd.DataFrame(index=dates, columns=["academic_period", "term"], dtype="object")
    for p in params.get("calendar.academic_periods"):
        m = (dates >= pd.Timestamp(p["start"])) & (dates <= pd.Timestamp(p["end"]))
        out.loc[m, "academic_period"] = p["period"]
        out.loc[m, "term"] = p["term"]
    if out["academic_period"].isna().any():
        missing = out.index[out["academic_period"].isna()]
        raise ValueError(f"Days without an academic period: {list(missing[:5])}")
    return out


def build() -> pd.DataFrame:
    dates = grid.days().tz_localize(None)
    cal = pd.DataFrame(index=pd.DatetimeIndex(dates, name="date"))
    cal["weekday"] = cal.index.weekday
    cal["is_weekend"] = cal["weekday"] >= 5

    hol = pd.DataFrame(json.loads(HOLIDAYS.read_text(encoding="utf-8")))
    hol["date"] = pd.to_datetime(hol["date"])
    hol = hol.groupby("date")[["name", "localName"]].first()
    cal["holiday_name"] = cal.index.map(hol["name"]).astype("object")
    cal["holiday_local_name"] = cal.index.map(hol["localName"]).astype("object")
    cal["is_public_holiday"] = cal["holiday_name"].notna()
    cal["is_religious_holiday"] = cal["holiday_local_name"].fillna("").str.contains("|".join(RELIGIOUS))

    holiday_eve = {pd.Timestamp(a["date"]): a["name"] for a in params.get("calendar.holiday_eve_halfdays")}
    cal["holiday_eve_name"] = cal.index.map(holiday_eve).astype("object")
    cal["is_holiday_eve_halfday"] = cal["holiday_eve_name"].notna()
    cal["halfday_start_hour"] = cal["is_holiday_eve_halfday"].map({True: params.get("calendar.halfday_start_hour"), False: None})

    cal = cal.join(academic_period(cal.index))
    cal["is_orientation"] = cal.index == pd.Timestamp(params.get("calendar.orientation_day"))

    pr = prayer_times()
    cal = cal.join(pr, how="left")
    if cal["dhuhr"].isna().any():
        raise ValueError("Some days have no prayer time")
    cal["is_friday"] = cal.index.day_name() == "Friday"
    cal["friday_prayer_time"] = cal["dhuhr"].where(cal["is_friday"])

    cal["day_type"] = [_day_type(r) for r in cal.itertuples()]
    return cal


def _day_type(r) -> str:
    if r.is_religious_holiday:
        return "religious_holiday"
    if r.is_public_holiday:
        return "public_holiday"
    week = "weekend" if r.is_weekend else "weekday"
    base = f"{week}_{r.academic_period}"
    return f"{base}_holiday_eve" if r.is_holiday_eve_halfday else base
