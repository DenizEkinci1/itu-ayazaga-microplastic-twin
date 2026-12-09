"""Scenario → airborne microplastic field on a 25 m grid (true + measured) and source contributions.

Model estimate — testable hypothesis, not a measurement. Equations and validation design: PARAMETERS.md.

  C_true = C_bg·f_PM10/(1 + Λ·τ) + Σ_k (K ⊛ Q_k) · S_shelter · (1 − f_leaf)
  C_measured = C_true + P_pollen · r_fp

Calibrated mode (default; Scenario.calibrated): f_PM10 = (PM10/PM10_ref)^γ from the İBB Maslak station
(twin.background) and the stability class moved towards neutral, index_eff = D + s·(index − D), with s fitted to
Maslak NO2 (twin.calibration). Literature mode: f_PM10 = 1 and s = 1.

Q_k (MP/s/cell): main-road tyres, campus-vehicle tyres, road-dust resuspension, people, pond.
K: ground-level Gaussian kernel (Briggs urban σ, SRDT/Turner class, dry + wet depletion), FFT convolution.
"""
from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, replace
from functools import lru_cache

import numpy as np
import pandas as pd

from twin import background as bgmod
from twin import io, layers, microplastics, params
from twin.fetch import CAMS, METEO

POINT_COLUMNS = ("id", "name", "lat", "lon")
SOURCES = ("traffic", "campus_vehicles", "road_dust", "people", "pond")
BACKGROUND = "background"
STABILITY = "ABCDEF"
NEUTRAL = "D"
AUTO = "auto"
S_PER_H = 3600
M_PER_KM = 1000
G_PER_UG = 1e-6
KG_M3_PER_G_CM3 = 1000
M_PER_UM = 1e-6
L_PER_M3 = 1000
MIN_PER_H = 60
HOURS_PER_DAY = 24
STOKES_DIVISOR = 18
TWO_OVER_PI_SQRT = math.sqrt(2 / math.pi)
HALF_TURN_DEG = 180                     # meteorological "from" direction → "to" direction
KEY_DIGITS_U, KEY_DIGITS_DIR, KEY_DIGITS_LAMBDA, KEY_DIGITS_SCALE = 2, 1, 9, 3   # cache-key rounding
DEPLETION_CACHE = 128                   # depletion-table cache per fractional class
EPS = 1e-12                             # guard against log(0)
KEY_DIGITS_STAB = 2                     # cache-key rounding of the fractional class
KERNEL_CACHE = 16                       # number of kernel FFTs kept in the cache (memory limit)


@dataclass(frozen=True)
class Scenario:
    """Full state of the interface sliders (units as in params field.sliders)."""
    wind_ms: float
    wind_dir_deg: float
    solar_w_m2: float
    cloud_pct: float
    precip_mm_h: float
    rh_pct: float
    temp_c: float
    main_traffic_veh_h: float
    speed_kmh: float
    stop_go: float
    population: float
    campus_vehicles_veh_h: float
    dry_days: float
    density_scale: float
    pond_water_mp_l: float
    pond_flux_scale: float
    pollen_m3: float
    false_positive_rate: float
    leaf_index: float
    stability: str = AUTO
    label: str = ""
    calibrated: bool = True                  # False: literature parameters only (constant background, s = 1)
    pm10_anchor: bgmod.Anchor | None = None  # measured Maslak PM10 of the loaded 2025 block


@dataclass
class Result:
    true: np.ndarray                     # MP/m³, (ny, nx)
    measured: np.ndarray                 # MP/m³ (expected sensor value, including pollen false positives)
    sources: dict[str, np.ndarray]       # contribution per source (background excluded)
    background: float
    points: pd.DataFrame                 # points: true, measured, below LOD, source contributions
    stability: str                       # nearest Pasquill letter of the scenario (display)
    stability_index: float               # fractional class (A=0 … F=5) used in the kernel (after calibration)
    shares: dict[str, float]             # source share of the campus mean (background included)
    campus_mean_true: float
    campus_mean_measured: float
    elapsed_s: float
    stability_index_raw: float = math.nan  # class of the scenario before calibration
    pm10: float | None = None            # PM10 that scales the background (None in literature mode)
    pm10_source: str = bgmod.SOURCE_LITERATURE
    background_factor: float = 1.0       # (PM10/PM10_ref)^γ


def _node(path: str) -> dict:
    """Sub-tree of params.yaml (each leaf is {value, unit, source|assumption})."""
    node = params.load()
    for part in path.split("."):
        node = node[part]
    return node


# --- physical helpers -----------------------------------------------------------------------
def speed_factor(v_kmh: float) -> float:
    """EMEP/EEA 2023 equation 5, tyre-wear speed correction S_T(V)."""
    s = params.get("field.tyre.speed_factor")
    if v_kmh < s["v_low_kmh"]:
        return s["s_low"]
    if v_kmh > s["v_high_kmh"]:
        return s["s_high"]
    return s["slope"] * v_kmh + s["intercept"]


def particle_mass_g() -> float:
    return microplastics.particle_mass_ug() * G_PER_UG


def tyre_mp_per_vkm(v_kmh: float) -> float:
    """≥10 µm tyre particles per vehicle-km: fleet EF_TSP × (1 − PM10 share) / m_p × S_T(V)."""
    t = _node("field.tyre")
    ef_pc = t["ef_tsp_pc_g_km"]["value"]
    lcf = t["hdv_lcf"]["value"]
    ef_hdv = t["hdv_axles"]["value"] / 2 * (lcf["a"] + lcf["b"] * t["hdv_load_factor"]["value"]) * ef_pc
    h = t["hdv_share"]["value"]
    ef = (1 - h) * ef_pc + h * ef_hdv
    return ef * (1 - t["pm10_fraction"]["value"]) / particle_mass_g() * speed_factor(v_kmh)


def silt_loading(base: float, dry_days: float, precip_mm_h: float) -> float:
    """Dry-period build-up sL(D) = sL_base·(max(D, D_min)/D_ref)^b; Egodawatta wash-off during rain."""
    r = _node("field.resuspension")
    sl = base * (max(dry_days, r["buildup_min_days"]["value"]) / r["buildup_ref_days"]["value"]) ** r["buildup_exponent"]["value"]
    return sl * (1 - washoff_fraction(precip_mm_h))


def washoff_fraction(precip_mm_h: float) -> float:
    """Egodawatta 2007: F_w = C_F(I)·(1 − exp(−k·I·t)); C_F rises linearly 0 → 0.5 up to 40 mm/h."""
    r = _node("field.resuspension")
    if precip_mm_h < r["wet_threshold_mm"]["value"]:
        return 0.0
    cf = r["capacity_factor"]["value"]
    c_f = cf["max"] * min(precip_mm_h / cf["knee_mmh"], 1.0)
    return c_f * (1 - math.exp(-r["washoff_k"]["value"] * precip_mm_h * r["rain_block_min"]["value"]))


def resuspension_mp_per_vkm(silt: float) -> float:
    """AP-42 13.2.1 equation 1: E = k·sL^0.91·W^1.02; (k_PM30 − k_PM10) for ≥10 µm, converted to a count with the MP mass fraction."""
    r = _node("field.resuspension")
    k = r["k_pm30_g_vkt"]["value"] - r["k_pm10_g_vkt"]["value"]
    e = k * silt ** r["exponent_sl"]["value"] * r["fleet_weight_t"]["value"] ** r["exponent_w"]["value"]
    return e * r["mp_mass_fraction"]["value"] / particle_mass_g()


def settling_velocity() -> float:
    """Stokes settling velocity v_s = ρ_p·g·d²/(18·μ), m/s."""
    d = params.get("microplastics.particle_diameter_um") * M_PER_UM
    rho = params.get("microplastics.particle_density") * KG_M3_PER_G_CM3
    return rho * params.get("field.dispersion.gravity") * d ** 2 / (STOKES_DIVISOR * params.get("field.dispersion.air_viscosity"))


def washout_per_s(precip_mm_h: float) -> float:
    """Λ = a·R^b (1/h → 1/s); same coefficients as the point model."""
    if precip_mm_h <= 0:
        return 0.0
    return params.get("microplastics.washout_a") * precip_mm_h ** params.get("microplastics.washout_b") / S_PER_H


def whitecap(u10: float) -> float:
    w = params.get("field.pond.whitecap")
    return w["a"] * max(u10, 0.0) ** w["b"]


def _idx(letter: str) -> float:
    return float(STABILITY.index(letter))


def _day_index(wind: float, solar: float) -> float:
    """Bilinear interpolation of the EPA 2000 SRDT table at its bin centres (A=0 … F=5)."""
    st = _node("field.stability")
    wc = st["wind_bin_centers_ms"]["value"]
    sc = st["solar_bin_centers_w_m2"]["value"][::-1]                   # convert to ascending order
    rows = [np.interp(solar, sc, [_idx(c) for c in row[::-1]]) for row in st["day_table"]["value"]]
    return float(np.interp(wind, wc, rows))


def _night_index(wind: float, cloud: float) -> float:
    """Pasquill–Turner night table: interpolation over wind and cloud cover (clear/overcast row centres)."""
    st = _node("field.stability")
    wc = st["wind_bin_centers_ms"]["value"]
    night = st["night_table"]["value"]
    clear = np.interp(wind, wc, [_idx(c) for c in night["clear"]])
    overcast = np.interp(wind, wc, [_idx(c) for c in night["overcast"]])
    return float(np.interp(cloud, st["cloud_centers_pct"]["value"], [clear, overcast]))


def stability_index(s: Scenario) -> float:
    """Fractional Pasquill class (A=0 … F=5). A manually chosen class is used as is; in automatic mode the
    table is interpolated linearly between its bin centres (avoids the artificial jumps of the discrete
    table at its bin edges). Radiation 0 → night; up to the centre of the lowest daytime bin the night
    and day indices are blended linearly."""
    if s.stability != AUTO:
        return _idx(s.stability)
    return auto_stability_index(s.wind_ms, s.solar_w_m2, s.cloud_pct)


def auto_stability_index(wind_ms: float, solar_w_m2: float, cloud_pct: float) -> float:
    """Fractional Pasquill class from wind, shortwave radiation and cloud cover (also used by twin.ml)."""
    low = _node("field.stability")["solar_bin_centers_w_m2"]["value"][-1]
    day = _day_index(wind_ms, max(solar_w_m2, low))
    w = min(max(solar_w_m2 / low, 0.0), 1.0)
    return (1 - w) * _night_index(wind_ms, cloud_pct) + w * day


def effective_index(index: float, calibrated: bool) -> float:
    """Calibrated stability sensitivity: the class is moved towards neutral D, D + s·(index − D)."""
    if not calibrated:
        return index
    d = _idx(NEUTRAL)
    return min(max(d + params.get("field.calibration.stability_sensitivity") * (index - d), 0.0), float(len(STABILITY) - 1))


def pm10_features(s: Scenario) -> dict[str, float]:
    """Scenario meteorology as the ERA5-named features of the scenario PM10 model (twin.calibration)."""
    rad = math.radians(s.wind_dir_deg)
    return {"wind_speed_10m": s.wind_ms, "wind_dir_sin": math.sin(rad), "wind_dir_cos": math.cos(rad),
            "shortwave_radiation": s.solar_w_m2, "cloud_cover": s.cloud_pct, "precipitation": s.precip_mm_h,
            "relative_humidity_2m": s.rh_pct, "temperature_2m": s.temp_c, "dry_days": s.dry_days,
            "stability_index": stability_index(s)}


def stability_class(s: Scenario) -> str:
    """Nearest Pasquill letter for display."""
    return STABILITY[int(round(stability_index(s)))]


def sigmas(index: float, x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Briggs urban σy, σz (a·x·(1 + b·x)^c) + initial spread; for a fractional class, logarithmic
    interpolation between the neighbouring classes."""
    b = params.get("field.dispersion.briggs_urban")
    lo = int(math.floor(index))
    hi = min(lo + 1, len(STABILITY) - 1)
    f = index - lo

    def one(letter):
        ay, by, cy = b["sigma_y"][letter]
        az, bz, cz = b["sigma_z"][letter]
        return ay * x * (1 + by * x) ** cy, az * x * (1 + bz * x) ** cz

    (sy0, sz0), (sy1, sz1) = one(STABILITY[lo]), one(STABILITY[hi])
    sy = np.exp((1 - f) * np.log(np.maximum(sy0, EPS)) + f * np.log(np.maximum(sy1, EPS)))
    sz = np.exp((1 - f) * np.log(np.maximum(sz0, EPS)) + f * np.log(np.maximum(sz1, EPS)))
    return (np.hypot(sy, params.get("field.dispersion.sigma_y0_m")),
            np.hypot(sz, params.get("field.dispersion.sigma_z0_m")))


@lru_cache(maxsize=DEPLETION_CACHE)
def _depletion_integral(index: float) -> tuple[np.ndarray, np.ndarray]:
    """I(x) = ∫₀ˣ dx'/σz(x') (for the dry-depletion exponent), tabulated in 1 m steps."""
    step = params.get("field.dispersion.depletion_step_m")
    x = np.arange(0.0, params.get("field.dispersion.kernel_max_m") + step, step)
    _, sz = sigmas(index, x)
    inv = 1 / sz
    return x, np.concatenate([[0.0], np.cumsum((inv[1:] + inv[:-1]) / 2 * step)])


# --- model ----------------------------------------------------------------------------------------
class Model:
    """Caches the layers and kernel FFTs; target evaluate(scn) ≤ 0.3 s."""

    def __init__(self, lay: layers.Layers | None = None):
        self.lay = lay or layers.load()
        ny, nx = self.lay.shape
        self.full = (2 * ny - 1 + ny - 1, 2 * nx - 1 + nx - 1)
        cell = self.lay.cell
        n = params.get("field.dispersion.kernel_subsamples")
        off = (np.arange(n) + layers.HALF) / n * cell - cell / 2
        self._sub = np.array(np.meshgrid(off, off)).reshape(2, -1).T          # sub-points inside the source cell
        self._dx = np.arange(-(nx - 1), nx) * cell
        self._dy = np.arange(-(ny - 1), ny) * cell
        self._wind_ratio: dict[float, np.ndarray] = {}
        self._kernels: dict[tuple, np.ndarray] = {}
        self.set_points(default_points())
        self._campus = self.lay.in_campus > 0
        self._cross_m = math.hypot(self.lay.x[-1], self.lay.y[-1])          # crossing length of the domain; τ = L/U

    def set_points(self, points: pd.DataFrame) -> None:
        """Points to evaluate (id, name, lat, lon); may be empty. Points outside the domain are rejected."""
        pts = points[list(POINT_COLUMNS)].reset_index(drop=True).copy()
        pts["id"] = pts["id"].astype(int)
        pts["lat"], pts["lon"] = pts["lat"].astype(float), pts["lon"].astype(float)
        if not pts.empty and not self.inside(pts["lat"], pts["lon"]).all():
            raise ValueError("point lies outside the model domain (video.bbox)")
        self.points = pts
        self._pxy = np.c_[self.lay.to_xy(pts["lat"].to_numpy(), pts["lon"].to_numpy())].reshape(-1, 2)

    def inside(self, lat, lon) -> np.ndarray:
        b = params.get("video.bbox")
        lat, lon = np.asarray(lat, float), np.asarray(lon, float)
        return (lat >= b["south"]) & (lat <= b["north"]) & (lon >= b["west"]) & (lon <= b["east"])

    # kernel
    def kernel_fft(self, index: float, u: float, wind_dir_deg: float, lam: float) -> np.ndarray:
        key = (round(index, KEY_DIGITS_STAB), round(u, KEY_DIGITS_U), round(wind_dir_deg, KEY_DIGITS_DIR), round(lam, KEY_DIGITS_LAMBDA))
        if key not in self._kernels:
            if len(self._kernels) >= KERNEL_CACHE:
                self._kernels.clear()
            self._kernels[key] = np.fft.rfft2(self._kernel(*key), self.full)       # same (rounded) inputs as the key
        return self._kernels[key]

    def _kernel(self, index: float, u: float, wind_dir_deg: float, lam: float) -> np.ndarray:
        to = math.radians(wind_dir_deg + HALF_TURN_DEG)          # direction the wind blows to
        ux, uy = math.sin(to), math.cos(to)
        xs, ts = _depletion_integral(index)
        v_s = settling_velocity()
        rmax = params.get("field.dispersion.kernel_max_m")
        ex = self._dx[None, None, :] - self._sub[:, 0, None, None]          # (sub-point, ny', nx')
        ey = self._dy[None, :, None] - self._sub[:, 1, None, None]
        x = ex * ux + ey * uy
        y = -ex * uy + ey * ux
        ok = (x > 0) & (ex * ex + ey * ey <= rmax * rmax)
        xp = x[ok]
        sy_, sz_ = sigmas(index, xp)
        vals = (np.exp(-y[ok] ** 2 / (2 * sy_ ** 2) - TWO_OVER_PI_SQRT * v_s / u * np.interp(xp, xs, ts) - lam * xp / u)
                / (math.pi * sy_ * sz_ * u))
        k = np.zeros(x.shape)
        k[ok] = vals
        return k.mean(axis=0)

    def wind_ratio(self, density_scale: float) -> np.ndarray:
        key = round(density_scale, KEY_DIGITS_SCALE)
        if key not in self._wind_ratio:
            self._wind_ratio[key] = layers.wind_ratio(self.lay, density_scale)
        return self._wind_ratio[key]

    # sources
    def emissions(self, s: Scenario) -> dict[str, np.ndarray]:
        lay = self.lay
        mp = _node("microplastics")
        f_t = math.exp(mp["temp_coef"]["value"] * (s.temp_c - mp["temp_ref"]["value"]))
        f_rh = math.exp(-mp["rh_coef"]["value"] * (s.rh_pct - mp["rh_ref"]["value"]))
        wet = s.precip_mm_h >= params.get("field.resuspension.wet_threshold_mm")
        f_wet = 1 - mp["wet_suppression"]["value"] if wet else 1.0
        stopgo = 1 + (s.stop_go - 1) * lay.stopgo
        main_vkm = lay.road_main * s.main_traffic_veh_h / S_PER_H / M_PER_KM            # vehicle-km/s/cell
        ct = _node("field.campus_traffic")
        campus_len = max(lay.road_campus.sum(), 1.0)
        campus_vkm = lay.road_campus / campus_len * s.campus_vehicles_veh_h / S_PER_H * ct["trip_km"]["value"]
        sl = params.get("field.resuspension.silt_loading_g_m2")
        resus = (main_vkm * resuspension_mp_per_vkm(silt_loading(sl["main"], s.dry_days, s.precip_mm_h))
                 + campus_vkm * resuspension_mp_per_vkm(silt_loading(sl["campus"], s.dry_days, s.precip_mm_h)))
        pe = _node("field.people")
        pond = _node("field.pond")
        pond_flux = (s.pond_water_mp_l * L_PER_M3 * pond["enrichment"]["value"] * s.pond_flux_scale
                     * (pond["eject_velocity_m_s"]["value"] * whitecap(s.wind_ms)
                        + pond["rain_splash_m_per_mm"]["value"] * s.precip_mm_h / S_PER_H))
        return {
            "traffic": main_vkm * tyre_mp_per_vkm(s.speed_kmh) * stopgo * f_t,
            "campus_vehicles": campus_vkm * tyre_mp_per_vkm(ct["speed_kmh"]["value"]) * stopgo * f_t,
            "road_dust": resus * f_t * f_rh * f_wet,
            "people": s.population * pe["outdoor_fraction"]["value"] * pe["emission_mp_s"]["value"] * lay.activity * f_rh,
            "pond": pond_flux * lay.pond * lay.cell ** 2,
        }

    # evaluation
    def evaluate(self, s: Scenario, index: float | None = None) -> Result:
        """index: fractional class to use instead of the scenario's (calibration fits only)."""
        t0 = time.perf_counter()
        lay = self.lay
        ny, nx = lay.shape
        raw = stability_index(s) if index is None else index
        index = round(effective_index(raw, s.calibrated), KEY_DIGITS_STAB)
        u = max(s.wind_ms, params.get("field.dispersion.wind_min_ms"))
        lam = washout_per_s(s.precip_mm_h)
        kf = self.kernel_fft(index, u, s.wind_dir_deg, lam)
        q = self.emissions(s)
        stack = np.stack([q[k] for k in SOURCES])
        conv = np.fft.irfft2(np.fft.rfft2(stack, self.full) * kf, self.full)[:, ny - 1:2 * ny - 1, nx - 1:2 * nx - 1]
        shelter = np.minimum(1 / self.wind_ratio(s.density_scale), params.get("field.morphology.shelter_max"))
        leaf = 1 - params.get("microplastics.leaf_capture") * lay.canopy * s.leaf_index
        local = {k: np.maximum(c, 0.0) * shelter * leaf for k, c in zip(SOURCES, conv)}
        if s.calibrated:
            # measured PM10 already contains rain scavenging, and the scenario model's precipitation feature gives its
            # response to the rain slider: no separate washout term on the background
            pm10, pm10_source = bgmod.scenario_pm10(pm10_features(s), s.pm10_anchor)
            f_pm10 = bgmod.factor(pm10)
            bg = params.get("microplastics.background") * f_pm10
        else:
            pm10, pm10_source, f_pm10 = None, bgmod.SOURCE_LITERATURE, 1.0
            bg = params.get("microplastics.background") / (1 + lam * self._cross_m / u)
        true = bg + sum(local.values())
        fp = s.pollen_m3 * s.false_positive_rate
        measured = true + fp
        pts = self._points(true, local, bg, fp)
        camp = self._campus
        means = {k: float(v[camp].mean()) for k, v in local.items()} | {BACKGROUND: bg}
        total = sum(means.values())
        return Result(true=true, measured=measured, sources=local, background=bg, points=pts,
                      stability=STABILITY[int(round(raw))], stability_index=index,
                      shares={k: v / total for k, v in means.items()},
                      campus_mean_true=float(true[camp].mean()), campus_mean_measured=float(measured[camp].mean()),
                      elapsed_s=time.perf_counter() - t0, stability_index_raw=raw, pm10=pm10,
                      pm10_source=pm10_source, background_factor=f_pm10)

    def _points(self, true, local, bg, fp) -> pd.DataFrame:
        px, py = self._pxy[:, 0], self._pxy[:, 1]
        out = self.points[["id", "name"]].copy()
        out["mp_true"] = self.lay.sample(true, px, py)
        out["mp_measured"] = out["mp_true"] + fp
        out["below_lod"] = out["mp_measured"] < lod_mp_m3()
        out[BACKGROUND] = bg
        for k, v in local.items():
            out[k] = self.lay.sample(v, px, py)
        return out


def default_points() -> pd.DataFrame:
    """The 9 sampling points of params.yaml (same as the 2025 dataset)."""
    return pd.DataFrame(params.get("points"))[list(POINT_COLUMNS)]


def lod_mp_m3() -> float:
    """Sensor LOD (MP/m³): 3·√blank / (flow × block duration × recovery) — same method as the point model."""
    se = _node("sensor")
    vol = se["flow_m3_per_h"]["value"] * params.get("meta.block_hours") * se["recovery"]["value"]
    return se["lod_sigma"]["value"] * math.sqrt(se["blank_mean"]["value"]) / vol


# --- scenario from the 2025 dataset ---------------------------------------------------------------------
def _hourly_json(path, key: str | None = None) -> pd.DataFrame:
    d = json.loads(path.read_text(encoding="utf-8"))
    h = (d[key] if key else d)["hourly"]
    idx = pd.DatetimeIndex(pd.to_datetime(h.pop("time"))).tz_localize(params.get("meta.timezone"))
    return pd.DataFrame(h, index=idx)


@lru_cache(maxsize=1)
def _external() -> tuple[pd.DataFrame, pd.DataFrame, pd.Series]:
    rad = _hourly_json(CAMS, "era5_radiation_cloud")
    pollen = _hourly_json(CAMS, "cams_pollen").sum(axis=1)
    precip = _hourly_json(METEO)["precipitation"]
    return rad, pollen.to_frame("pollen"), precip


def dry_days_before(ts: pd.Timestamp, precip: pd.Series) -> float:
    """Days since the last measurable-rain hour (≥0.254 mm, AP-42) before the block start."""
    wet = precip[(precip.index < ts) & (precip >= params.get("field.resuspension.wet_threshold_mm"))]
    if wet.empty:
        return float(params.get("field.sliders")["dry_days"][1])
    return (ts - wet.index[-1]).total_seconds() / S_PER_H / HOURS_PER_DAY


def block_starts(tables: dict | None = None) -> list[pd.Timestamp]:
    met = (tables or {}).get("meteo_points")
    met = met if met is not None else io.read("meteo_points")
    return sorted(met["block_start"].unique())


def from_2025(block: str | pd.Timestamp, tables: dict | None = None) -> Scenario:
    """Turns one 4-hour block of the 2025 dataset into a scenario (new parameters use the params defaults)."""
    tz = params.get("meta.timezone")
    ts = pd.Timestamp(block)
    ts = ts.tz_localize(tz) if ts.tz is None else ts.tz_convert(tz)
    bh = params.get("meta.block_hours")

    def row(name: str) -> pd.DataFrame:
        df = (tables or {}).get(name)
        df = df if df is not None else io.read(name)
        sel = df[df["block_start"] == ts]
        if sel.empty:
            raise KeyError(f"{name}: block {ts} is not in the 2025 dataset")
        return sel

    met = row("meteo_points")
    tr = row("traffic_mainroad").iloc[0]
    pop = row("campus_population").iloc[0]
    veh = row("campus_vehicles").iloc[0]
    pond = row("pond_water").iloc[0]
    rad, pollen, precip = _external()
    hours = pd.date_range(ts, periods=bh, freq="h")
    rad_b = rad.reindex(hours).mean()
    u_e = (met["wind_speed_grid"] * np.sin(np.radians(met["wind_direction_deg"]))).mean()
    v_n = (met["wind_speed_grid"] * np.cos(np.radians(met["wind_direction_deg"]))).mean()
    fp = _node("field")
    scn = Scenario(
        wind_ms=float(met["wind_speed_grid"].mean()),
        wind_dir_deg=float((math.degrees(math.atan2(u_e, v_n)) + 360) % 360),
        solar_w_m2=float(rad_b["shortwave_radiation"]),
        cloud_pct=float(rad_b["cloud_cover"]),
        precip_mm_h=float(met["precipitation_mm"].mean() / bh),
        rh_pct=float(met["relative_humidity"].mean()),
        temp_c=float(met["temperature_grid"].mean()),
        main_traffic_veh_h=float(tr["est_volume"] / bh),
        speed_kmh=float(tr["avg_speed_kmh"]),
        stop_go=fp["stop_go"]["multiplier"]["value"],
        population=float(pop["total_population_mean"]),
        campus_vehicles_veh_h=float((veh["entries_total"] + veh["exits_total"]) / bh),
        dry_days=dry_days_before(ts, precip),
        density_scale=1.0,
        pond_water_mp_l=float(pond["water_mp_per_l"]),
        pond_flux_scale=fp["pond"]["flux_scale"]["value"],
        pollen_m3=float(pollen.reindex(hours)["pollen"].mean()),
        false_positive_rate=fp["pollen"]["false_positive_rate"]["value"],
        leaf_index=float(met["leaf_index"].mean()),
        label=ts.strftime("%Y-%m-%d %H:%M"),
    )
    block = bgmod.block_pm10(ts)
    if block is None:
        return scn
    pm10, share = block
    return replace(scn, pm10_anchor=bgmod.anchor(pm10, share, pm10_features(scn)))


def default_scenario(tables: dict | None = None) -> Scenario:
    return from_2025(params.get("field.default_block"), tables)


def fallback_scenario() -> Scenario:
    """Manual scenario from the middle of the slider ranges when the 2025 outputs are missing (output/ not built)."""
    sl = params.get("field.sliders")
    fp = _node("field")
    mid = {k: (v[0] + v[1]) / 2 for k, v in sl.items()}
    return Scenario(**{**mid, "stop_go": fp["stop_go"]["multiplier"]["value"], "density_scale": 1.0,
                       "pond_water_mp_l": fp["pond"]["water_mp_per_l_default"]["value"],
                       "pond_flux_scale": fp["pond"]["flux_scale"]["value"],
                       "false_positive_rate": fp["pollen"]["false_positive_rate"]["value"],
                       "precip_mm_h": 0.0, "dry_days": fp["resuspension"]["buildup_ref_days"]["value"]},
                    label="manual (no 2025 data)")
