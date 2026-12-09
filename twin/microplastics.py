"""Airborne microplastics per point (MP/m³, ≥10–20 µm regime): true and measured.

C_true = [C_bg · f_PM10 + S_local · f_wind · f_boundary_layer · f_temperature · f_humidity · f_wet · f_water · f_wash] · f_leaf · ε
S_local = k_traffic·coef_traffic·traffic·f_direction + k_people·coef_people·activity + k_vehicle·coef_vehicle·vehicles
All constants are in params.yaml → microplastics.*, sensor.*
f_PM10 = (PM10/PM10_ref)^γ from the measured İBB Maslak PM10 of the same hour (twin.background; gaps filled by the
calibration model), so the regional background follows the real coarse-particle level of 2025. The measured series
already contains the effects of temperature and rain scavenging, so no modelled temperature, washout or recovery factor
is applied to the background (they would count those effects twice).
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from twin import background as bgmod
from twin import grid, params, points

UM3_TO_CM3 = 1e-12
G_TO_UG = 1e6
HOUR_H = 1.0
SPHERE_COEF, VOLUME_DIM = math.pi / 6, 3


def _bearing(lat1, lon1, lat2, lon2) -> float:
    p1, p2, dl = math.radians(lat1), math.radians(lat2), math.radians(lon2 - lon1)
    x = math.sin(dl) * math.cos(p2)
    y = math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl)
    return (math.degrees(math.atan2(x, y)) + 360) % 360


def road_geometry(pts: pd.DataFrame) -> pd.DataFrame:
    """Nearest main-road anchor of each point: distance and bearing from the point to the road."""
    rows = {}
    for pid, p in pts.iterrows():
        best = min(params.get("microplastics.road_anchors"),
                   key=lambda a: points.haversine_m(p.lat, p.lon, a["lat"], a["lon"]))
        rows[pid] = {"road": best["name"], "road_distance_m": points.haversine_m(p.lat, p.lon, best["lat"], best["lon"]),
                     "road_bearing_deg": _bearing(p.lat, p.lon, best["lat"], best["lon"])}
    return pd.DataFrame(rows).T


def wetness(precip: np.ndarray) -> np.ndarray:
    """Surface wetness: 1 during rain, then decays with an e-folding time (lagged effect)."""
    decay = math.exp(-HOUR_H / params.get("microplastics.wet_decay_h"))
    w, out = 0.0, np.zeros(len(precip))
    for i, p in enumerate(precip):
        w = 1.0 if p >= params.get("microplastics.wet_threshold_mm") else w * decay
        out[i] = w
    return out


def factors(met: pd.DataFrame, p: pd.Series, geo: pd.Series) -> dict[str, np.ndarray]:
    P = params.get
    u = np.maximum(met["wind_speed_ms"].to_numpy(), P("meteo.wind_speed_min"))
    blh = np.maximum(met["boundary_layer_height_m"].to_numpy(), P("microplastics.blh_min"))
    rain = met["precipitation_mm"].to_numpy()
    if geo["road_distance_m"] >= P("microplastics.direction_min_distance_m"):
        # if the wind blows from the direction of the road, the point is downwind
        cosang = np.cos(np.radians(met["wind_direction_deg"].to_numpy() - geo["road_bearing_deg"]))
        direction = 1 + P("microplastics.direction_amplitude") * cosang
    else:
        direction = np.ones(len(met))
    return {
        "f_wind": (P("microplastics.wind_ref") / u) ** P("microplastics.wind_exponent"),
        "f_blh": (P("microplastics.blh_ref") / blh) ** P("microplastics.blh_exponent"),
        "f_temp": np.exp(P("microplastics.temp_coef") * (met["temperature_c"].to_numpy() - P("microplastics.temp_ref"))),
        "f_rh": np.exp(-P("microplastics.rh_coef") * (met["relative_humidity"].to_numpy() - P("microplastics.rh_ref"))),
        "f_wet": 1 - P("microplastics.wet_suppression") * wetness(rain),
        "f_water": np.full(len(met), P("microplastics.water_surface_factor") if p.is_water else 1.0),
        "f_leaf": 1 - P("microplastics.leaf_capture") * p.canopy_cover * met["leaf_index"].to_numpy(),
        "f_wash": np.exp(-P("microplastics.washout_a") * rain ** P("microplastics.washout_b") * HOUR_H),
        "f_direction": direction,
    }


def hourly(pts, met_h, tr_h, veh_h, act, rng: np.random.Generator) -> pd.DataFrame:
    P = params.get
    geo = road_geometry(pts)
    traffic = (tr_h["probe_vehicles"] / tr_h["probe_vehicles"].mean()).to_numpy()
    inside = (veh_h["balance_inside"] / veh_h["balance_inside"].mean()).to_numpy()
    frames = []
    for pid, p in pts.iterrows():
        met = met_h[met_h["point_id"] == pid]
        f = factors(met, p, geo.loc[pid])
        gate = f"entries_gate_{pid}"
        if gate in veh_h:
            flow = (veh_h[gate] + veh_h[f"exits_gate_{pid}"]).to_numpy(float)
            vehicle = flow / flow.mean()
        else:
            vehicle = inside
        s_traffic = P("microplastics.k_traffic") * p.coef_traffic * traffic * f["f_direction"]
        s_people = P("microplastics.k_people") * p.coef_people * act[pid].to_numpy()
        s_vehicle = P("microplastics.k_vehicle") * p.coef_vehicle * vehicle
        local = (s_traffic + s_people + s_vehicle) * f["f_wind"] * f["f_blh"] * f["f_temp"] * f["f_rh"] * f["f_wet"] * f["f_water"]
        sigma = P("microplastics.process_sigma")
        eps = np.exp(rng.normal(-sigma ** 2 / 2, sigma, len(met)))
        f["f_bg_pm10"] = bgmod.hourly_factor(met.index)
        background = P("microplastics.background") * f["f_bg_pm10"]
        c = (background + local * f["f_wash"]) * f["f_leaf"] * eps
        # counterfactual: same hour without rain on the local sources (no wetness or washout); the measured background
        # cannot be separated from its rain, so it is the same in both
        c_no_rain = (background + local / f["f_wet"]) * f["f_leaf"] * eps
        rain = met["precipitation_mm"].to_numpy()
        frames.append(pd.DataFrame({
            "point_id": pid, "mp_true": c, "rain_effect": c / c_no_rain,
            "src_traffic": s_traffic, "src_people": s_people, "src_vehicle": s_vehicle,
            **f,
            "dry_dep_flux": c * P("microplastics.dry_deposition_velocity") * HOUR_H,
            "wet_dep_flux": c / f["f_wash"] * (1 - f["f_wash"]) * P("microplastics.wet_column_height"),
            "precipitation_mm": rain,
        }, index=met.index))
    return pd.concat(frames)


def particle_mass_ug() -> float:
    d = params.get("microplastics.particle_diameter_um")
    return params.get("microplastics.particle_density") * SPHERE_COEF * d ** VOLUME_DIM * UM3_TO_CM3 * G_TO_UG


def to_blocks(h: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    h = h.assign(block_start=grid.block_start(h.index))
    mean_cols = ["mp_true", "src_traffic", "src_people", "src_vehicle", "f_wind", "f_blh", "f_temp", "f_rh",
                 "f_wet", "f_leaf", "f_wash", "f_bg_pm10", "f_direction", "rain_effect"]
    b = h.groupby(["block_start", "point_id"]).agg(
        {**{c: "mean" for c in mean_cols}, "dry_dep_flux": "sum", "wet_dep_flux": "sum", "precipitation_mm": "sum"})
    b = b.rename(columns={"dry_dep_flux": "dry_dep_mp_m2", "wet_dep_flux": "wet_dep_mp_m2"}).reset_index()
    b["mp_true_ug_m3"] = b["mp_true"] * particle_mass_ug()
    return add_measurement(b, rng)


def add_measurement(b: pd.DataFrame, rng: np.random.Generator) -> pd.DataFrame:
    """Sensor: block volume V = flow × 4 h; counts ~ Poisson(C·V·efficiency) + Poisson(blank); blank-corrected."""
    P = params.get
    vol = P("sensor.flow_m3_per_h") * P("meta.block_hours")
    eff_vol = vol * P("sensor.recovery")
    blank = P("sensor.blank_mean")
    counts = rng.poisson(b["mp_true"].to_numpy() * eff_vol) + rng.poisson(blank, len(b))
    lod_counts = blank + P("sensor.lod_sigma") * math.sqrt(blank)
    measured = np.maximum(counts - blank, 0) / eff_vol
    below = counts < lod_counts
    b["sample_volume_m3"] = vol
    b["sensor_counts"] = counts
    b["lod_mp_m3"] = (lod_counts - blank) / eff_vol
    b["below_lod"] = below
    b["mp_measured"] = np.where(below, np.nan, measured)
    b["mp_measured_lod_sub"] = np.where(below, b["lod_mp_m3"] / 2, measured)
    b["mp_measured_ug_m3"] = b["mp_measured"] * particle_mass_ug()
    return b
