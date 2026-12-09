"""One-command build: uv run python -m twin.build (once beforehand: uv run python -m twin.fetch)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from twin import (buildings, calendar, cohort, events, grid, io, meteo, microplastics, params, people, plots, points,
                  pond, traffic, validate, vehicles)

STREAMS = ("events", "traffic", "traffic_holdout", "vehicles", "turnstile", "people_points", "microplastics", "sensor")


def rngs() -> dict[str, np.random.Generator]:
    """Independent, stable random stream per module (from a single seed)."""
    seqs = np.random.SeedSequence(params.get("meta.seed")).spawn(len(STREAMS))
    return {name: np.random.default_rng(s) for name, s in zip(STREAMS, seqs)}


def build_m1() -> dict:
    pts = points.table()
    cal = calendar.build()
    ev = events.build(cal, pts)
    cal = cal.join(events.daily_flags(ev, cal))
    met_h = meteo.point_hourly(pts)
    return {"pts": pts, "cal": cal, "ev": ev, "met_h": met_h, "tables": {
        "points": pts.reset_index(), "calendar_2025": cal.reset_index(), "events_2025": ev,
        "meteo_points": meteo.to_blocks(met_h), "buildings": buildings.load()}}


def build_m2(m1: dict, r: dict) -> dict:
    tr_h, tr_meta = traffic.hourly(r["traffic"])
    tr_meta["holdout_jan2025"] = traffic.holdout(r["traffic_holdout"])
    veh_h, veh_b = vehicles.build(m1["cal"], m1["ev"], r["vehicles"])
    return {"tr_h": tr_h, "veh_h": veh_h, "traffic_meta": tr_meta, "tables": {
        "traffic_mainroad": traffic.to_blocks(tr_h), "campus_vehicles": veh_b}}


def build_m3(m1: dict, m2: dict, r: dict) -> dict:
    idx = grid.hourly_index()
    turn = people.turnstile(m1["cal"], m1["ev"], r["turnstile"])
    base = people.base_population(m1["cal"], idx)
    pop = people.campus_population(base, turn, m2["veh_h"])
    met_h = m1["met_h"]
    pond_id = m1["pts"].index[m1["pts"]["is_water"]][0]
    act = people.activity(idx, m1["cal"], m1["pts"], turn, m2["veh_h"], met_h[met_h["point_id"] == pond_id], base)
    pp_h = people.people_points(act, m1["pts"], r["people_points"])
    turn_b = cohort.to_blocks(idx, turn.to_dict("series"), ["entries", "exits", "rejected"], ["balance"], grid.block_start)
    pop_b = pop.assign(block_start=grid.block_start(idx)).groupby("block_start").agg(
        {**{c: "last" for c in pop.columns}, "total_population": ["mean", "last"]})
    pop_b.columns = [f"{a}_{b}" if a == "total_population" else a for a, b in pop_b.columns]
    return {"turn": turn, "pop": pop, "pp_h": pp_h, "act": act, "tables": {
        "turnstile_people": turn_b, "campus_population": pop_b.reset_index(),
        "people_points": people.points_to_blocks(pp_h)}}


def build_m4(m1: dict, m2: dict, m3: dict, r: dict) -> dict:
    mp_h = microplastics.hourly(m1["pts"], m1["met_h"], m2["tr_h"], m2["veh_h"], m3["act"], r["microplastics"])
    pond_id = m1["pts"].index[m1["pts"]["is_water"]][0]
    pond_h = pond.hourly(mp_h, pond_id)
    return {"mp_h": mp_h, "pond_h": pond_h, "tables": {
        "microplastics": microplastics.to_blocks(mp_h, r["sensor"]), "pond_water": pond.to_blocks(pond_h)}}


def build_all() -> dict:
    r = rngs()
    m1 = build_m1()
    m2 = build_m2(m1, r)
    m3 = build_m3(m1, m2, r)
    m4 = build_m4(m1, m2, m3, r)
    return {"m1": m1, "m2": m2, "m3": m3, "m4": m4,
            "tables": {**m1["tables"], **m2["tables"], **m3["tables"], **m4["tables"]}}


def write(result: dict) -> bool:
    for name, df in result["tables"].items():
        io.write(df, name)
    rep = io.OUT / "reports"
    rep.mkdir(parents=True, exist_ok=True)
    (rep / "traffic_calibration.json").write_text(
        json.dumps(result["m2"]["traffic_meta"], ensure_ascii=False, indent=2), encoding="utf-8")
    text, ok = validate.report(result["tables"], result)
    (rep / "validation.md").write_text(text, encoding="utf-8")
    validate.literature_table(result["tables"], result).to_csv(rep / "literature_comparison.csv", index=False)
    pd.Series(params.assumptions(), name="assumption_param").to_csv(rep / "assumptions.csv", index=False)
    plots.all_plots(result)
    return ok


def main() -> None:
    result = build_all()
    ok = write(result)
    for name, df in result["tables"].items():
        print(f"{name:18s} {len(df):6d} rows")
    print(f"validation: {'PASS' if ok else 'FAIL'} → output/reports/validation.md")
    if not ok:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
