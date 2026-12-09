"""3-D flow visualisation (PyVista): diagnostic wind field + microplastic particle transport.

Model (not WRF): Open-Meteo/ERA5 2025 wind → log profile, ridge speed-up, terrain following
(removal of the slope-normal component + vertical velocity along slopes), canopy/leaf reduction. Terrain: Copernicus DEM.
Particles are released from the 9 points in proportion to the block concentration (microplastics.mp_true); turbulence,
settling and rain-enhanced wet deposition are applied. Time is visually compressed.

Usage: uv run python -m twin.flow3d  →  output/video/flow_model_3d.mp4
"""
from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pyvista as pv

from twin import dem, io, params, tiles

M_PER_DEG_LAT = 110_540.0
M_PER_DEG_LON_EQ = 111_320.0
REF_HEIGHT_M = 10.0                     # reference height of the ERA5 wind
SPEEDUP_CLIP = (0.6, 1.6)
GREEN_MARGIN = 12                       # threshold for green (forest/park) pixels in the OSM tile
CANOPY_SMOOTH = 5                       # canopy-mask smoothing (pixel box, grid cell)
WINDOW = (1920, 1080)
BG_BOTTOM, BG_TOP = "#fcfcfb", "#dfe8f2"
STREAM_CMAP = ["#6da7ec", "#3987e5", "#2a78d6", "#1c5cab", "#0d366b"]
PARTICLE_CMAP = ["#ffe08a", "#f5a524", "#eb6834", "#c7381f", "#7a1a0e"]
COLUMN_RADIUS_M, COLUMN_SCALE_M = 14.0, 22.0
TUBE_RADIUS_M = 4.5
STREAM_STEP_CELLS, STREAM_MAX_STEPS = 0.4, 600
STREAM_CLIM = (0.0, 6.0)
PARTICLE_SIZE = 7
CAMERA_ELEVATION_DEG, CAMERA_DISTANCE, CAMERA_SWEEP_DEG = 40.0, 3.6, 10.0
ATTRIBUTION = "© OpenStreetMap contributors"
BUILDING_COLOR, BUILDING_EDGE = "#f1ede6", "#b9b4aa"
DATE_FONT_FILE = "/System/Library/Fonts/Supplemental/Arial Bold.ttf"
DATE_FONT_SIZE = 26
DATE_MARGIN_PX = (48, 96)                # left and top margin
DATE_COLOR = "#1f1f1e"
PANEL_LOC_X, PANEL_WIDTH = 0.715, 0.27            # chart panel (normalised window coordinates)
PANEL_TOP, PANEL_CHART_H, PANEL_GAP = 0.80, 0.095, 0.034
PANEL_HEADER_FONT, PANEL_TICK_SIZE = 13, 13
PANEL_FULL_COLOR, PANEL_PROGRESS_COLOR, PANEL_GRID = "#d9d8d2", "#2a78d6", "#ecebe6"
PANEL_DOT_SIZE, PANEL_Y_PAD, PANEL_HEADER_GAP_PX = 9, 0.12, 4
PANEL_LINE_W, PANEL_PROGRESS_W = 2, 3
HOURS_PER_DAY = 24
PANEL_CARD = (0.700, 0.035, 0.29, 0.93)          # panel background card: x, y, width, height
PANEL_CARD_RGBA = (255, 255, 255, 225)
SCENE_SHIFT = 0.30                                # shift the 3-D scene to the left (VTK WindowCenter)
DAYS_SHORT = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = ["", "January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"]
WIND_TO_OFFSET_DEG = 180                # meteorological "from" direction → "to" direction
GRID_EDGE_EPS = 1e-6
CAMERA_AZIMUTH_DEG = 200                # view from the south-west
SURFACE_AMBIENT, SURFACE_DIFFUSE = 0.35, 0.75
ATTRIBUTION_FONT = 6
MOVIE_QUALITY = 8
MIN_COLUMN_MP = 0.1
XYZ = 3
RELEASE_JITTER_CELLS = 1 / XYZ
STREAM_OPACITY = 0.85


class Terrain:
    def __init__(self):
        self.lons, self.lats, self.h = dem.load()
        self.lat0 = float(self.lats.mean())
        self.x = (self.lons - self.lons[0]) * M_PER_DEG_LON_EQ * math.cos(math.radians(self.lat0))
        self.y = (self.lats - self.lats[0]) * M_PER_DEG_LAT
        self.dx, self.dy = self.x[1] - self.x[0], self.y[1] - self.y[0]
        self.hy, self.hx = np.gradient(self.h, self.dy, self.dx)
        self.v_exag = params.get("flow3d.vertical_exaggeration")
        self.img, self.extent = tiles.mosaic()
        self.canopy = self._canopy_from_tiles()
        self.speedup = np.clip(1 + params.get("flow3d.ridge_speedup") * (self.h - self.h.mean()) / self.h.std(), *SPEEDUP_CLIP)

    def to_xy(self, lat, lon):
        return ((np.asarray(lon) - self.lons[0]) * M_PER_DEG_LON_EQ * math.cos(math.radians(self.lat0)),
                (np.asarray(lat) - self.lats[0]) * M_PER_DEG_LAT)

    def _tex_uv(self, LAT, LON):
        xt, yt = tiles.mercator(LAT.ravel(), LON.ravel())
        x0, x1, yb, ytop = self.extent
        return (xt - x0) / (x1 - x0), (yb - yt) / (yb - ytop)

    def _canopy_from_tiles(self) -> np.ndarray:
        """Green-area (forest/park) share in the OSM tile → canopy cover [0, 1]."""
        LON, LAT = np.meshgrid(self.lons, self.lats)
        u, v = self._tex_uv(LAT, LON)
        H, W, _ = self.img.shape
        px = np.clip((u * (W - 1)).astype(int), 0, W - 1)
        py = np.clip(((1 - v) * (H - 1)).astype(int), 0, H - 1)
        rgb = self.img.astype(int)
        green = (rgb[..., 1] > rgb[..., 0] + GREEN_MARGIN) & (rgb[..., 1] > rgb[..., 2] + GREEN_MARGIN)
        k = CANOPY_SMOOTH
        pad = np.pad(green.astype(float), k, mode="edge")
        cs = pad.cumsum(0).cumsum(1)
        box = (cs[2 * k:, 2 * k:] - cs[:-2 * k, 2 * k:] - cs[2 * k:, :-2 * k] + cs[:-2 * k, :-2 * k]) / (2 * k) ** 2
        return box[py, px].reshape(LAT.shape)

    def sample(self, field: np.ndarray, x: np.ndarray, y: np.ndarray) -> np.ndarray:
        """Bilinear interpolation on a regular grid."""
        fx = np.clip(x / self.dx, 0, len(self.x) - 1 - GRID_EDGE_EPS)
        fy = np.clip(y / self.dy, 0, len(self.y) - 1 - GRID_EDGE_EPS)
        i, j = fx.astype(int), fy.astype(int)
        tx, ty = fx - i, fy - j
        return (field[j, i] * (1 - tx) * (1 - ty) + field[j, i + 1] * tx * (1 - ty)
                + field[j + 1, i] * (1 - tx) * ty + field[j + 1, i + 1] * tx * ty)

    def surface(self) -> pv.StructuredGrid:
        X, Y = np.meshgrid(self.x, self.y)
        grid = pv.StructuredGrid(X, Y, self.h * self.v_exag)
        LON, LAT = np.meshgrid(self.lons, self.lats)
        u, v = self._tex_uv(LAT, LON)
        grid.active_texture_coordinates = np.c_[u.reshape(LAT.shape).ravel(order="F"), v.reshape(LAT.shape).ravel(order="F")]
        return grid


def wind(t: Terrain, st: dict, x, y, z_agl):
    """Diagnostic wind (u, v, w) in m/s — x, y local metres, z metres above ground."""
    P = params.get
    z0 = P("flow3d.z0_m")["open"]
    to = math.radians(st["dir_from"] + WIND_TO_OFFSET_DEG)
    u0, v0 = st["speed"] * math.sin(to), st["speed"] * math.cos(to)
    z = np.maximum(z_agl, z0)
    prof = np.log((z + z0) / z0) / math.log((REF_HEIGHT_M + z0) / z0)
    decay = np.exp(-z / P("flow3d.terrain_decay_m"))
    canopy = t.sample(t.canopy, x, y)
    red = P("meteo.canopy_wind_reduction_leafoff") + (P("meteo.canopy_wind_reduction_leafon")
                                                      - P("meteo.canopy_wind_reduction_leafoff")) * st["leaf"]
    factor = prof * (1 + (t.sample(t.speedup, x, y) - 1) * decay) * (1 - canopy * red * decay)
    u, v = u0 * factor, v0 * factor
    hx, hy = t.sample(t.hx, x, y), t.sample(t.hy, x, y)
    dot = (u * hx + v * hy) / (1 + hx ** 2 + hy ** 2)
    u, v = u - dot * hx * decay, v - dot * hy * decay       # make parallel to the terrain
    w = (u * hx + v * hy) * decay                             # vertical velocity along the slope
    return u, v, w


def wind_volume(t: Terrain, st: dict) -> pv.StructuredGrid:
    levels = np.array(params.get("flow3d.levels_m"), float)
    X, Y, L = np.meshgrid(t.x, t.y, levels, indexing="xy")
    H = np.repeat(t.h[:, :, None], len(levels), axis=2)
    grid = pv.StructuredGrid(X, Y, (H + L) * t.v_exag)
    u, v, w = wind(t, st, X.ravel(order="F"), Y.ravel(order="F"), L.ravel(order="F"))
    grid["wind"] = np.c_[u, v, w * t.v_exag]
    grid["speed"] = np.sqrt(u ** 2 + v ** 2 + w ** 2)
    return grid


def streamlines(t: Terrain, st: dict) -> pv.PolyData | None:
    vol = wind_volume(t, st)
    nx, ny = params.get("flow3d.streamline_seeds")
    sx, sy = np.meshgrid(np.linspace(t.x[1], t.x[-2], nx), np.linspace(t.y[1], t.y[-2], ny))
    sx, sy = sx.ravel(), sy.ravel()
    seed_z = params.get("flow3d.levels_m")[1]
    sz = (t.sample(t.h, sx, sy) + seed_z) * t.v_exag
    lines = vol.streamlines_from_source(pv.PolyData(np.c_[sx, sy, sz]), vectors="wind", integration_direction="both",
                                        initial_step_length=STREAM_STEP_CELLS, step_unit="cl",
                                        max_steps=STREAM_MAX_STEPS, max_length=float(max(t.x[-1], t.y[-1])))
    return lines.tube(radius=TUBE_RADIUS_M) if lines.n_points else None


def buildings_mesh(t: Terrain) -> pv.PolyData | None:
    """Extrudes the on-campus buildings in 3-D on the terrain by their heights (vertical exaggeration included)."""
    from twin import buildings
    b = buildings.load()
    b = b[b["in_campus"]]
    meshes = []
    for ring, h in zip(buildings.rings(b), b["height_m"]):
        x, y = t.to_xy(ring[:-1, 1], ring[:-1, 0])
        if len(x) < XYZ:
            continue
        base = float(t.sample(t.h, x, y).min()) * t.v_exag
        poly = pv.PolyData(np.c_[x, y, np.full(len(x), base)], faces=[len(x), *range(len(x))]).triangulate()
        meshes.append(poly.extrude((0, 0, float(h) * t.v_exag), capping=True))
    return pv.merge(meshes) if meshes else None


def blend(a: dict, b: dict, w: float) -> dict:
    """Linear transition between two block states (via the wind vector components)."""
    def uv(s):
        r = math.radians(s["dir_from"])
        return s["speed"] * math.sin(r), s["speed"] * math.cos(r)
    (ua, va), (ub, vb) = uv(a), uv(b)
    u, v = ua + (ub - ua) * w, va + (vb - va) * w
    return {"block": a["block"], "speed": math.hypot(u, v),
            "dir_from": (math.degrees(math.atan2(u, v)) + 360) % 360,
            "leaf": a["leaf"] + (b["leaf"] - a["leaf"]) * w, "rain": a["rain"],
            "mp": a["mp"] + (b["mp"] - a["mp"]) * w}


def block_states(week: list[str]) -> list[dict]:
    met = io.read("meteo_points")
    mp = io.read("microplastics")
    tz = params.get("meta.timezone")
    lo, hi = pd.Timestamp(week[0], tz=tz), pd.Timestamp(week[1], tz=tz) + pd.Timedelta(days=1)
    met = met[(met["block_start"] >= lo) & (met["block_start"] < hi)]
    mp = mp[(mp["block_start"] >= lo) & (mp["block_start"] < hi)]
    out = []
    for blk, m in met.groupby("block_start"):
        out.append({"block": blk, "speed": float(m["wind_speed_grid"].mean()),
                    "dir_from": float(m["wind_direction_deg"].iloc[0]), "leaf": float(m["leaf_index"].mean()),
                    "rain": float(m["precipitation_mm"].max()),
                    "mp": mp[mp["block_start"] == blk].set_index("point_id")["mp_true"]})
    return out


class Particles:
    def __init__(self, rng):
        self.rng = rng
        self.pos = np.zeros((0, XYZ))
        self.val = np.zeros(0)
        self.age = np.zeros(0, int)

    def emit(self, t: Terrain, src_xy: np.ndarray, mp: pd.Series, per_frame: float):
        n = self.rng.poisson(np.maximum(mp.to_numpy(), 0) * per_frame)
        if n.sum() == 0:
            return
        xy = np.repeat(src_xy, n, axis=0) + self.rng.normal(0, t.dx * RELEASE_JITTER_CELLS, (n.sum(), 2))
        z = np.full(n.sum(), float(params.get("flow3d.particle_release_height_m")))
        self.pos = np.vstack([self.pos, np.c_[xy, z]])
        self.val = np.concatenate([self.val, np.repeat(mp.to_numpy(), n)])
        self.age = np.concatenate([self.age, np.zeros(n.sum(), int)])

    def step(self, t: Terrain, st: dict):
        if not len(self.pos):
            return
        P = params.get
        dt = P("flow3d.time_compression_s")
        u, v, w = wind(t, st, self.pos[:, 0], self.pos[:, 1], self.pos[:, 2])
        turb = self.rng.normal(0, 1, self.pos.shape) * np.array(
            [P("flow3d.turbulence_ms"), P("flow3d.turbulence_ms"), P("flow3d.turbulence_vertical_ms")])
        settle = P("flow3d.settling_ms") * (P("flow3d.rain_settling_factor") if st["rain"] > 0 else 1.0)
        self.pos[:, 0] += (u + turb[:, 0]) * dt
        self.pos[:, 1] += (v + turb[:, 1]) * dt
        self.pos[:, 2] += (w + turb[:, 2] - settle) * dt
        self.pos[:, 2] = np.minimum(self.pos[:, 2], params.get("flow3d.levels_m")[-1])   # model ceiling
        self.age += 1
        keep = ((self.pos[:, 2] > 0) & (self.pos[:, 0] >= 0) & (self.pos[:, 0] <= t.x[-1])
                & (self.pos[:, 1] >= 0) & (self.pos[:, 1] <= t.y[-1])
                & (self.age < P("flow3d.particle_lifetime_frames")))
        self.pos, self.val, self.age = self.pos[keep], self.val[keep], self.age[keep]

    def polydata(self, t: Terrain) -> pv.PolyData | None:
        if not len(self.pos):
            return None
        zabs = (t.sample(t.h, self.pos[:, 0], self.pos[:, 1]) + self.pos[:, 2]) * t.v_exag
        pd_ = pv.PolyData(np.c_[self.pos[:, :2], zabs])
        pd_["mp"] = self.val
        return pd_


def num(v: float, nd: int) -> str:
    return f"{v:,.{nd}f}"


def panel_series(week: list[str]) -> list[dict]:
    """Block series shown in the panel (scene week)."""
    tz = params.get("meta.timezone")
    lo, hi = pd.Timestamp(week[0], tz=tz), pd.Timestamp(week[1], tz=tz) + pd.Timedelta(days=1)
    sel = lambda d: d[(d["block_start"] >= lo) & (d["block_start"] < hi)]
    met, mp = sel(io.read("meteo_points")), sel(io.read("microplastics"))
    pop, tr = sel(io.read("campus_population")), sel(io.read("traffic_mainroad"))
    blk = params.get("meta.block_hours")
    g = lambda d, col, how="mean": d.groupby("block_start")[col].agg(how).to_numpy()
    return [
        {"label": "Temperature", "unit": "°C", "nd": 1, "y": g(met, "temperature_c")},
        {"label": "Campus population", "unit": "people", "nd": 0, "y": pop["total_population_mean"].to_numpy()},
        {"label": "Main-road traffic", "unit": "vehicles/h", "nd": 0, "y": tr["est_volume"].to_numpy() / blk},
        {"label": "Wind speed", "unit": "m/s", "nd": 1, "y": g(met, "wind_speed_grid")},
        {"label": "Precipitation", "unit": "mm / 4 h", "nd": 1, "y": g(met, "precipitation_mm", "max")},
        {"label": "Mean microplastics (9 points)", "unit": "MP/m³", "nd": 1, "y": g(mp, "mp_true")},
    ]


class Panel:
    """Parameter charts on the right edge (PyVista Chart2D) + title/value texts."""

    def __init__(self, p: pv.Plotter, series: list[dict]):
        self.series = series
        blk = params.get("meta.block_hours")
        self.x = np.arange(len(series[0]["y"])) * blk
        self.items = []
        cx, cy, cw, chh = PANEL_CARD
        self.card = pv.Chart2D(size=(cw, chh), loc=(cx, cy), x_label="", y_label="")
        self.card.background_color = PANEL_CARD_RGBA
        self.card.border_color = PANEL_GRID
        self.card.x_axis.visible = False
        self.card.y_axis.visible = False
        p.add_chart(self.card)
        for i, s in enumerate(series):
            y0 = PANEL_TOP - i * (PANEL_CHART_H + PANEL_GAP)
            ch = pv.Chart2D(size=(PANEL_WIDTH, PANEL_CHART_H), loc=(PANEL_LOC_X, y0), x_label="", y_label="")
            ch.background_color = "white"
            ch.border_color = PANEL_GRID
            ch.line(self.x, s["y"], color=PANEL_FULL_COLOR, width=PANEL_LINE_W)
            prog = ch.line(self.x[:1], s["y"][:1], color=PANEL_PROGRESS_COLOR, width=PANEL_PROGRESS_W)
            dot = ch.scatter(self.x[:1], s["y"][:1], color=PANEL_PROGRESS_COLOR, size=PANEL_DOT_SIZE, style="o")
            ymin, ymax = float(np.min(s["y"])), float(np.max(s["y"]))
            pad = (ymax - ymin) * PANEL_Y_PAD or 1.0
            ch.x_range = [0, float(self.x[-1] + blk)]
            ch.y_range = [ymin - pad, ymax + pad]
            ch.x_axis.tick_locations = list(range(0, int(self.x[-1] + blk), HOURS_PER_DAY))
            ch.x_axis.tick_labels = DAYS_SHORT[:len(ch.x_axis.tick_locations)]
            for ax in (ch.x_axis, ch.y_axis):
                ax.tick_label_size = PANEL_TICK_SIZE
                ax.grid = False
            p.add_chart(ch)
            W, H = WINDOW
            txt = p.add_text("", position=(int(PANEL_LOC_X * W), int((y0 + PANEL_CHART_H) * H) + PANEL_HEADER_GAP_PX),
                             font_size=PANEL_HEADER_FONT, color=DATE_COLOR, font_file=DATE_FONT_FILE)
            self.items.append((ch, prog, dot, txt))

    def update(self, pos: float):
        """pos: block index + fraction (linear between blocks)."""
        blk = params.get("meta.block_hours")
        i = min(int(pos), len(self.x) - 1)
        j = min(i + 1, len(self.x) - 1)
        w = pos - int(pos)
        for s, (ch, prog, dot, txt) in zip(self.series, self.items):
            v = s["y"][i] + (s["y"][j] - s["y"][i]) * w
            xs = np.r_[self.x[:i + 1], pos * blk]
            ys = np.r_[s["y"][:i + 1], v]
            prog.update(xs, ys)
            dot.update([pos * blk], [v])
            txt.SetInput(f"{s['label']}   {num(v, s['nd'])} {s['unit']}")


def _camera(p: pv.Plotter, t: Terrain, frac: float):
    cx, cy = t.x[-1] / 2, t.y[-1] / 2
    span = max(t.x[-1], t.y[-1]) * CAMERA_DISTANCE / 2
    az = math.radians(CAMERA_AZIMUTH_DEG + CAMERA_SWEEP_DEG * frac)   # slow rotation
    el = math.radians(CAMERA_ELEVATION_DEG)
    p.camera_position = [(cx + span * math.cos(el) * math.sin(az), cy + span * math.cos(el) * math.cos(az),
                          t.h.mean() * t.v_exag + span * math.sin(el)),
                         (cx, cy, t.h.mean() * t.v_exag), (0, 0, 1)]
    p.camera.SetWindowCenter(SCENE_SHIFT, 0.0)


def main() -> None:
    dem.fetch()
    tiles.fetch()
    t = Terrain()
    pts = io.read("points").set_index("point_id")
    src = np.c_[t.to_xy(pts["lat"].to_numpy(), pts["lon"].to_numpy())]
    lo, hi = params.get("video.mp_color_range")
    per_frame = params.get("flow3d.particles_per_mp") / params.get("flow3d.frames_per_block")
    out = io.OUT / "video"
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(params.get("meta.seed"))

    p = pv.Plotter(off_screen=True, window_size=WINDOW)
    p.set_background(BG_BOTTOM, top=BG_TOP)
    p.add_mesh(t.surface(), texture=pv.numpy_to_texture(t.img), smooth_shading=True, ambient=SURFACE_AMBIENT, diffuse=SURFACE_DIFFUSE)
    p.add_text(ATTRIBUTION, position="lower_right", font_size=ATTRIBUTION_FONT, color="#6b6a63")
    p.enable_anti_aliasing("fxaa")   # ssaa breaks the scaling of the Chart2D panel
    p.open_movie(str(out / "flow_model_3d.mp4"), framerate=params.get("flow3d.fps"), quality=MOVIE_QUALITY)

    bmesh = buildings_mesh(t)
    if bmesh is not None:
        p.add_mesh(bmesh, color=BUILDING_COLOR, show_edges=False, smooth_shading=False, ambient=SURFACE_AMBIENT,
                   diffuse=SURFACE_DIFFUSE)
        p.add_mesh(bmesh.extract_feature_edges(), color=BUILDING_EDGE, line_width=1)

    fpb = params.get("flow3d.frames_per_block")
    scenes = [block_states(w) for w in params.get("video.weeks")]
    total = sum(len(sc) for sc in scenes) * fpb
    frame = 0
    actors = {}
    panel = None
    for states, week in zip(scenes, params.get("video.weeks")):
        parts = Particles(rng)                       # new scene: particles are reset
        if panel is not None:
            p.remove_chart(panel.card)
            for ch, _, _, txt in panel.items:
                p.remove_chart(ch)
                p.remove_actor(txt)
        panel = Panel(p, panel_series(week))
        first = states[0]["block"]
        if "date" in actors:
            p.remove_actor(actors.pop("date"))
        actors["date"] = p.add_text(f"{MONTHS[first.month]} {first.year}",
                                    position=(DATE_MARGIN_PX[0], WINDOW[1] - DATE_MARGIN_PX[1]),
                                    font_size=DATE_FONT_SIZE, color=DATE_COLOR, font_file=DATE_FONT_FILE)
        for i, st0 in enumerate(states):
            st1 = states[min(i + 1, len(states) - 1)]
            for k in range(fpb):
                st = blend(st0, st1, k / fpb)
                for key in ("stream", "columns", "particles"):
                    if key in actors:
                        p.remove_actor(actors.pop(key))
                lines = streamlines(t, st)
                if lines is not None:
                    actors["stream"] = p.add_mesh(lines, scalars="speed", cmap=STREAM_CMAP, clim=STREAM_CLIM,
                                                  opacity=STREAM_OPACITY, show_scalar_bar=False, smooth_shading=True)
                cols = pv.MultiBlock()
                for (pid, v), (x, y) in zip(st["mp"].items(), src):
                    base = t.sample(t.h, np.array([x]), np.array([y]))[0] * t.v_exag
                    height = max(v, MIN_COLUMN_MP) * COLUMN_SCALE_M
                    c = pv.Cylinder(center=(x, y, base + height / 2), direction=(0, 0, 1), radius=COLUMN_RADIUS_M,
                                    height=height)
                    c["mp"] = np.full(c.n_points, v)
                    cols.append(c)
                actors["columns"] = p.add_mesh(cols.combine(), scalars="mp", cmap=PARTICLE_CMAP, clim=[lo, hi],
                                               show_scalar_bar=False, smooth_shading=True)
                parts.emit(t, src, st["mp"], per_frame)
                parts.step(t, st)
                cloud = parts.polydata(t)
                if cloud is not None:
                    actors["particles"] = p.add_mesh(cloud, scalars="mp", cmap=PARTICLE_CMAP, clim=[lo, hi],
                                                     render_points_as_spheres=True, point_size=PARTICLE_SIZE,
                                                     show_scalar_bar=False)
                panel.update(i + k / fpb)
                _camera(p, t, frame / total)
                p.write_frame()
                frame += 1
    p.screenshot(str(out / "flow_model_3d_frame.png"))
    p.close()
    print(f"video: {out / 'flow_model_3d.mp4'} ({frame} frames)")


if __name__ == "__main__":
    main()
