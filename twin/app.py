"""Scenario interface: airborne microplastic field on the 3-D Ayazağa model (PyVista + trame, local).

When a slider changes, twin.field.Model is re-evaluated and the 3-D colour field, the point columns and the readout
panel are updated. By default the field model runs in calibrated mode (background from the measured İBB Maslak PM10,
stability sensitivity fitted to Maslak NO2; twin.calibration); a switch selects literature parameters only.
Model estimate — testable hypothesis, not a measurement. Binds to 127.0.0.1 only; keeps no scenario log.

Usage: uv run python -m twin.app [--port 8080] [--server] [--data-dir output] [--points-file output/ui_points.json]
"""
from __future__ import annotations

import argparse
import json
import math
import os
from dataclasses import asdict, replace
from pathlib import Path

import numpy as np
import pandas as pd
import pyvista as pv
from trame.app import get_server
from trame.ui.vuetify3 import VAppLayout
from trame.widgets import html, vtk as vtk_widgets, vuetify3 as v3
from vtkmodules.vtkRenderingCore import vtkCellPicker

from twin import background, field, flow3d, io, params

HOST = "127.0.0.1"
DEFAULT_PORT = 8080
TABLES = ("meteo_points", "traffic_mainroad", "campus_population", "campus_vehicles", "pond_water")
HYPOTHESIS = "Model estimate — testable hypothesis, not a measurement"
TITLE = "Ayazağa Microplastic Twin · Scenario Interface"
PRIMARY, WARN = "#1c5cab", "#b3541e"
CMAP = ["#fff5c2", "#ffd36b", "#f5a524", "#eb6834", "#c7381f", "#7a1a0e"]
SOURCE_COLORS = {"traffic": "#c7381f", "campus_vehicles": "#8e6bbf", "road_dust": "#f5a524", "people": "#e0b27a",
                 "pond": "#3987e5", "background": "#b9b4aa"}
SOURCE_LABELS = {"traffic": "Main-road tyres", "campus_vehicles": "Campus vehicles", "road_dust": "Road dust",
                 "people": "People", "pond": "Pond", "background": "Background"}
LEFT_W, RIGHT_W, BAR_H = 340, 330, 56
WINDOW = (1180, 820)
FIELD_LIFT_M = 6.0                       # the colour field is drawn this far above the terrain (avoids z-fighting)
FIELD_OPACITY = 0.55
COLUMN_RADIUS_M, COLUMN_SCALE_M, MIN_COLUMN = 14.0, 22.0, 0.1
CAMERA_ZOOM = 1.35
PERCENT = 100
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
TICKS = 5
THUMB_PX = 14
POINTS_FILE_NAME = "ui_points.json"      # point list edited in the interface (under output/, not in git)
MAX_POINTS, MAX_NAME_LEN = 30, 40
TABLE_COLS = 4                          # number of columns of the point table (name, true, measured, actions)
PICK_TOLERANCE = 0.0005

# Slider definition: (state key, label, unit, decimals, source note, is assumption, is new parameter)
NEW_PARAMS_GROUP = "Under-studied parameters"
GROUPS = [
    ("Meteorology", "ERA5 / Open-Meteo", [
        ("wind_ms", "Wind speed (10 m)", "m/s", 1, "Gaussian dilution C ∝ 1/U; below 1 m/s the model uses 1 m/s (calm-wind limit)", False, False),
        ("wind_dir_deg", "Wind direction (from)", "°", 0, "", False, False),
        ("solar_w_m2", "Solar radiation", "W/m²", 0, "", False, False),
        ("cloud_pct", "Cloud cover", "%", 0, "affects night-time stability only; the daytime class comes from radiation", False, False),
        ("precip_mm_h", "Precipitation", "mm/h", 1, "Λ = a·R^0.61 (Jung 2023)", False, False),
        ("rh_pct", "Relative humidity", "%", 0, "", False, False),
        ("temp_c", "Temperature", "°C", 1, "", False, False),
        ("leaf_index", "Leaf state", "", 2, "leaf capture × canopy", False, False),
    ]),
    ("Traffic and people", "İBB · simulation", [
        ("main_traffic_veh_h", "Main-road traffic", "vehicles/h", 0, "", False, False),
        ("speed_kmh", "Mean speed", "km/h", 0, "EMEP/EEA 2023 tyre-wear speed factor S_T(V)", False, True),
        ("stop_go", "Stop-and-go factor (junctions)", "×", 1, "upper bound Stalnaker 1996", True, True),
        ("population", "Campus population", "people", 0, "", False, False),
        ("campus_vehicles_veh_h", "On-campus vehicles", "vehicles/h", 0, "", False, False),
    ]),
    (NEW_PARAMS_GROUP, "6 new", [
        ("density_scale", "Building density scale λp", "×", 2, "Macdonald 1998 d, z₀ · Macdonald 2000 canopy profile", False, True),
        ("dry_days", "Antecedent dry days", "days", 1, "AP-42 sL^0.91 · Egodawatta 2007 C_F · exponent b", True, True),
        ("pond_water_mp_l", "Pond water MP", "MP/L", 2, "2025 pond mass balance; ≈0 contribution at realistic concentrations (the pond is a net sink)", False, True),
        ("pond_flux_scale", "Pond water→air flux coefficient", "×", 0, "Monahan 1980 W(U) · coefficient", True, True),
        ("pollen_m3", "Pollen load", "grains/m³", 0, "CAMS · affects the measured value only", False, True),
        ("false_positive_rate", "Pollen false-positive rate", "", 3, "Nile Red · rate", True, True),
    ]),
]
SLIDER_KEYS = [k for _, _, rows in GROUPS for k, *_ in rows]
STABILITY_ITEMS = [{"title": "Automatic (SRDT / Turner)", "value": field.AUTO}] + [
    {"title": f"{c} — {d}", "value": c} for c, d in zip(field.STABILITY, (
        "very unstable", "unstable", "slightly unstable", "neutral", "slightly stable", "stable"))]


def load_tables(data_dir: Path) -> dict[str, pd.DataFrame]:
    return {n: pd.read_parquet(data_dir / "parquet" / f"{n}.parquet") for n in TABLES}


def _block_items(blocks: list[pd.Timestamp]) -> tuple[list[dict], list[dict]]:
    months = flow3d.MONTHS
    days = sorted({b.normalize() for b in blocks})
    day_items = [{"title": f"{d.day} {months[d.month]} {d.year} · {DAYS[d.dayofweek]}", "value": d.strftime("%Y-%m-%d")}
                 for d in days]
    bh = params.get("meta.block_hours")
    hours = sorted({b.hour for b in blocks})
    hour_items = [{"title": f"{h:02d}:00–{(h + bh) % flow3d.HOURS_PER_DAY:02d}:00", "value": h} for h in hours]
    return day_items, hour_items


def _fmt(v: float, nd: int) -> str:
    return f"{v:,.{nd}f}"


def _color(v: float) -> str:
    lo, hi = params.get("video.mp_color_range")
    t = min(max((v - lo) / (hi - lo), 0.0), 1.0)
    return CMAP[min(int(t * len(CMAP)), len(CMAP) - 1)]


class App:
    def __init__(self, server=None, data_dir: Path | None = None, points_file: Path | None = None):
        self.server = server or get_server(client_type="vue3")
        self.state, self.ctrl = self.server.state, self.server.controller
        self.data_dir = data_dir or io.OUT
        self.points_file = points_file or io.OUT / POINTS_FILE_NAME
        self.model = field.Model()
        self.lay = self.model.lay
        self.points_note = self._load_points()
        self.tables, self.blocks, self.error = None, [], ""
        self.baseline = self._fallback()
        self._load_data()
        self._ref: tuple[field.Scenario, field.Result] | None = None
        self._view_ready = False
        self._suspend = False
        self._view_angle: float | None = None
        self.state.trame__title = TITLE
        self._build_scene()
        self._init_state()
        self.layout = self._build_ui()
        self._view_ready = True
        self.state.change(*SLIDER_KEYS, "stability", "calibrated")(self.on_change)
        self.state.change("show_buildings", "show_points")(self.on_layers)
        self.ctrl.trigger("map_click")(self.map_click)
        self.update()

    def _load_data(self):
        """Loads the 2025 tables and the default block; if any step fails, switches to the no-data mode."""
        manual = " The sliders can still be used for a manual scenario."
        try:
            tables = load_tables(self.data_dir)
        except FileNotFoundError:
            self.error = (f"The 2025 tables were not found in {self.data_dir / 'parquet'}. Run "
                          "`uv run python -m twin.build` first." + manual)
            return
        try:
            baseline = field.default_scenario(tables)
        except FileNotFoundError as exc:
            self.error = f"External input file missing ({exc.filename}); run `uv run python -m twin.fetch`." + manual
            return
        except KeyError as exc:
            self.error = f"The default block ({params.get('field.default_block')}) is not in the 2025 tables: {exc}." + manual
            return
        self.tables, self.blocks, self.baseline = tables, field.block_starts(tables), baseline

    @staticmethod
    def _fallback() -> field.Scenario:
        """Manual scenario without data; the pollen load is 0 because no pollen data exist (no false positives shown)."""
        return replace(field.fallback_scenario(), pollen_m3=0.0)

    # --- scene -------------------------------------------------------------------------------------
    def _build_scene(self):
        t = flow3d.Terrain()
        self.terrain = t
        v_exag = t.v_exag
        self.plotter = pv.Plotter(off_screen=True, window_size=WINDOW)
        p = self.plotter
        p.set_background(flow3d.BG_BOTTOM, top=flow3d.BG_TOP)
        self.terrain_actor = p.add_mesh(t.surface(), texture=pv.numpy_to_texture(t.img), ambient=flow3d.SURFACE_AMBIENT,
                                        diffuse=flow3d.SURFACE_DIFFUSE)
        X, Y = np.meshgrid(self.lay.x, self.lay.y)
        self.field_grid = pv.StructuredGrid(X, Y, self.lay.elevation * v_exag + FIELD_LIFT_M)
        self.field_grid["mp"] = np.zeros(X.size)
        lo, hi = params.get("video.mp_color_range")
        self.clim = [lo, hi]
        self.field_actor = p.add_mesh(self.field_grid, scalars="mp", cmap=CMAP, clim=self.clim, opacity=FIELD_OPACITY,
                                      show_scalar_bar=False)
        b = flow3d.buildings_mesh(t)
        self.building_actors = [p.add_mesh(b, color=flow3d.BUILDING_COLOR, ambient=flow3d.SURFACE_AMBIENT,
                                           diffuse=flow3d.SURFACE_DIFFUSE),
                                p.add_mesh(b.extract_feature_edges(), color=flow3d.BUILDING_EDGE, line_width=1)]
        self.columns_actor = None
        p.add_text(flow3d.ATTRIBUTION, position="lower_right", font_size=flow3d.ATTRIBUTION_FONT, color="#6b6a63")
        p.enable_anti_aliasing("fxaa")
        self.reset_camera()

    def reset_camera(self):
        cam = self.plotter.camera
        if self._view_angle is None:
            self._view_angle = cam.GetViewAngle()
        cam.SetViewAngle(self._view_angle)                          # zoom() narrows the view angle; restore it on every reset
        flow3d._camera(self.plotter, self.terrain, 0.0)
        self.plotter.camera.SetWindowCenter(0.0, 0.0)
        self.plotter.camera.zoom(CAMERA_ZOOM)
        self._push()

    def _push(self):
        """Pushes the remote image to the browser (once the view exists)."""
        if self._view_ready:
            self.ctrl.view_update()

    def _columns(self, pts: pd.DataFrame) -> pv.PolyData | None:
        if pts.empty:
            return None
        cols = []
        px, py = self.model._pxy[:, 0], self.model._pxy[:, 1]
        base = self.lay.sample(self.lay.elevation, px, py) * self.terrain.v_exag
        for v, x, y, z in zip(pts["mp_true"], px, py, base):
            h = min(max(v, MIN_COLUMN), self.clim[1]) * COLUMN_SCALE_M       # clipped at the top of the colour scale
            c = pv.Cylinder(center=(x, y, z + h / 2), direction=(0, 0, 1), radius=COLUMN_RADIUS_M, height=h)
            c["mp"] = np.full(c.n_points, v)
            cols.append(c)
        return pv.merge(cols)

    # --- state -------------------------------------------------------------------------------------
    def _init_state(self):
        s = self.state
        for k, v in asdict(self.baseline).items():
            s[k] = v
        s.baseline = {k: getattr(self.baseline, k) for k in SLIDER_KEYS}
        s.error = self.error
        day_items, hour_items = _block_items(self.blocks) if self.blocks else ([], [])
        s.day_items, s.hour_items = day_items, hour_items
        ts = pd.Timestamp(params.get("field.default_block"))
        s.sel_day, s.sel_hour = (ts.strftime("%Y-%m-%d"), ts.hour) if self.blocks else (None, None)
        s.show_buildings, s.show_points = True, True
        s.busy = False
        s.points_rows, s.shares_rows, s.kpi, s.n_points = [], [], {}, 0
        s.add_mode, s.new_name, s.new_lat, s.new_lon = False, "", "", ""
        s.edit_id, s.edit_name = None, ""
        s.point_error, s.points_note = "", self.points_note
        s.when_title, s.when_sub = "", ""
        s.calibrated = self.baseline.calibrated
        s.calib = {}

    def scenario(self) -> field.Scenario:
        """Validates the client state and turns it into a scenario: non-numeric or non-finite values fall back to the
        loaded block value, out-of-range values are clamped to the slider limits; stability is 'auto' or A–F only."""
        ranges = params.get("field.sliders")
        vals = {}
        for k in SLIDER_KEYS:
            try:
                v = float(self.state[k])
            except (TypeError, ValueError):
                v = math.nan
            lo, hi, _ = ranges[k]
            vals[k] = min(max(v, lo), hi) if math.isfinite(v) else getattr(self.baseline, k)
        stab = self.state.stability
        stab = stab if stab == field.AUTO or (isinstance(stab, str) and stab in field.STABILITY and len(stab) == 1) else field.AUTO
        calibrated = self.state.calibrated if isinstance(self.state.calibrated, bool) else True
        return replace(self.baseline, **vals, stability=stab, calibrated=calibrated)

    def on_change(self, **_):
        if not self._suspend:
            self.update()

    def update(self):
        s = self.state
        s.busy = True
        scn = self.scenario()
        r = self.model.evaluate(scn)
        base = replace(self.baseline, calibrated=scn.calibrated)            # reference in the same parameter mode
        if self._ref is None or self._ref[0] != base:
            self._ref = (base, self.model.evaluate(base))
        ref = self._ref[1]
        self.result = r
        self.field_grid["mp"] = r.true.ravel(order="F")
        if self.columns_actor is not None:
            self.plotter.remove_actor(self.columns_actor)
            self.columns_actor = None
        cols = self._columns(r.points)
        if cols is not None:
            self.columns_actor = self.plotter.add_mesh(cols, scalars="mp", cmap=CMAP, clim=self.clim,
                                                       show_scalar_bar=False)
            self.columns_actor.SetVisibility(bool(s.show_points))
        for a in self.building_actors:
            a.SetVisibility(bool(s.show_buildings))
        rows = []
        for _, p in r.points.iterrows():
            rows.append({"id": int(p["id"]), "name": p["name"], "true": _fmt(p["mp_true"], 2),
                         "measured": _fmt(p["mp_measured"], 2), "color": _color(p["mp_true"]),
                         "lod": bool(p["below_lod"])})
        s.points_rows = rows
        s.n_points = len(rows)
        s.shares_rows = [{"key": k, "label": SOURCE_LABELS[k], "pct": round(v * PERCENT, 1),
                          "pct_txt": _fmt(v * PERCENT, 0), "color": SOURCE_COLORS[k]} for k, v in r.shares.items()]
        if rows:
            mean_t, mean_m = float(r.points["mp_true"].mean()), float(r.points["mp_measured"].mean())
            ref_t, ref_m = float(ref.points["mp_true"].mean()), float(ref.points["mp_measured"].mean())
            pollen_share = (mean_m - mean_t) / mean_m if mean_m > 0 else 0.0
            kpi = {"mean_true": _fmt(mean_t, 2), "mean_measured": _fmt(mean_m, 2),
                   "delta_true": self._delta(mean_t, ref_t), "delta_measured": self._delta(mean_m, ref_m),
                   "pollen": _fmt(pollen_share * PERCENT, 0)}
        else:
            kpi = {"mean_true": "—", "mean_measured": "—", "delta_true": "", "delta_measured": "", "pollen": "—"}
        s.kpi = {**kpi, "elapsed": _fmt(r.elapsed_s, 2),
                 "cells": _fmt(r.true.size, 0), "lod": _fmt(field.lod_mp_m3(), 2)}
        s.stability_now = r.stability
        s.stability_idx = (_fmt(r.stability_index_raw, 1) if not scn.calibrated
                           else f"{_fmt(r.stability_index_raw, 1)} → {_fmt(r.stability_index, 1)}")
        s.calib = self._calib(scn, r)
        s.legend_ticks = [_fmt(x, 0) for x in np.linspace(*self.clim, TICKS)]
        self._when(scn, r)
        s.busy = False
        self._push()

    @staticmethod
    def _calib(scn: field.Scenario, r: field.Result) -> dict:
        """Readout of the background and stability calibration (what is data, what is literature)."""
        lit = params.get("microplastics.background")
        out = {"calibrated": scn.calibrated, "background": _fmt(r.background, 2), "literature_bg": _fmt(lit, 1),
               "sensitivity": _fmt(params.get("field.calibration.stability_sensitivity"), 2),
               "pm10_ref": _fmt(params.get("field.calibration.background_pm10_ref_ug_m3"), 1)}
        if scn.calibrated:
            out |= {"pm10": _fmt(r.pm10, 1), "factor": _fmt(r.background_factor, 2), "source": r.pm10_source,
                    "measured": r.pm10_source in (background.SOURCE_MEASURED, background.SOURCE_GAPFILLED,
                                                  background.SOURCE_ADJUSTED)}
        return out

    @staticmethod
    def _delta(now: float, ref: float) -> str:
        if ref <= 0 or abs(now / ref - 1) < 1 / PERCENT / 2:
            return ""
        return ("+" if now > ref else "−") + _fmt(abs(now / ref - 1) * PERCENT, 0) + "%"

    def _when(self, scn: field.Scenario, r: field.Result):
        if scn.label and scn.label[0].isdigit():
            ts = pd.Timestamp(scn.label)
            bh = params.get("meta.block_hours")
            self.state.when_title = f"{ts.day} {flow3d.MONTHS[ts.month]} {ts.year}"
            self.state.when_sub = (f"{DAYS[ts.dayofweek]} {ts:%H}:00–{(ts.hour + bh) % flow3d.HOURS_PER_DAY:02d}:00"
                                   f" · stability {r.stability}{self._mode(scn)}")
        else:
            self.state.when_title = scn.label or "Manual scenario"
            self.state.when_sub = f"stability {r.stability}{self._mode(scn)}"

    @staticmethod
    def _mode(scn: field.Scenario) -> str:
        return " · calibrated (İBB Maslak)" if scn.calibrated else " · literature parameters"

    # --- actions ----------------------------------------------------------------------------------
    def load_block(self):
        if self.tables is None:
            return
        ts = pd.Timestamp(f"{self.state.sel_day} {int(self.state.sel_hour):02d}:00")
        try:
            self.baseline = field.from_2025(ts, self.tables)
        except KeyError as exc:
            self.state.error = str(exc)
            return
        self.state.error = ""
        self._apply(self.baseline)

    def load_default(self):
        if self.tables is None:
            self.baseline = self._fallback()
        else:
            self.baseline = field.default_scenario(self.tables)
            ts = pd.Timestamp(params.get("field.default_block"))
            self.state.sel_day, self.state.sel_hour = ts.strftime("%Y-%m-%d"), ts.hour
        self._apply(self.baseline)

    def _apply(self, scn: field.Scenario):
        """Sets the sliders to the scenario; the change callback is suppressed and the model is evaluated once."""
        self._suspend = True
        try:
            with self.state:
                for k in SLIDER_KEYS:
                    self.state[k] = getattr(scn, k)
                self.state.stability = scn.stability
                self.state.baseline = {k: getattr(scn, k) for k in SLIDER_KEYS}
        finally:
            self._suspend = False
        self.update()

    def on_layers(self, **_):
        """Building/point visibility: only actor visibility changes; the model is not re-evaluated."""
        for a in self.building_actors:
            a.SetVisibility(bool(self.state.show_buildings))
        if self.columns_actor is not None:
            self.columns_actor.SetVisibility(bool(self.state.show_points))
        self._push()

    # --- points: add / rename / delete (output/ui_points.json) -------------------------------
    def _load_points(self) -> str:
        """Loads the saved point list; if missing or invalid, uses the 9 points of params.yaml."""
        if not self.points_file.exists():
            return ""
        try:
            pts = pd.DataFrame(json.loads(self.points_file.read_text(encoding="utf-8")))
            if len(pts) > MAX_POINTS:
                raise ValueError(f"at most {MAX_POINTS} points")
            if not pts.empty:
                pts["name"] = pts["name"].astype(str)
            self.model.set_points(pts if not pts.empty else pd.DataFrame(columns=field.POINT_COLUMNS))
            return ""
        except (OSError, ValueError, KeyError, TypeError) as exc:
            self.model.set_points(field.default_points())
            return f"{self.points_file.name} could not be read ({exc}); using the 9 default points."

    def _save_points(self):
        self.points_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.points_file.with_name(f"{self.points_file.stem}.{os.getpid()}.tmp")
        tmp.write_text(json.dumps(self.model.points.to_dict("records"), ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(tmp, self.points_file)

    def _apply_points(self, pts: pd.DataFrame):
        self.model.set_points(pts)
        self._save_points()
        self._ref = None                                            # reference (percent change) with the new points
        self.state.point_error = ""
        self.update()

    def _clean_name(self, name, exclude_id: int | None = None) -> str:
        name = " ".join(str(name or "").split())
        if not name:
            raise ValueError("The point name cannot be empty.")
        if len(name) > MAX_NAME_LEN:
            raise ValueError(f"The point name can have at most {MAX_NAME_LEN} characters.")
        others = self.model.points[self.model.points["id"] != exclude_id]["name"].str.casefold()
        if name.casefold() in set(others):
            raise ValueError(f"A point named '{name}' already exists.")
        return name

    @staticmethod
    def _parse_coord(value) -> float:
        try:
            v = float(str(value).strip().replace(",", "."))
        except ValueError:
            raise ValueError("Latitude and longitude must be numbers (e.g. 41.1045).") from None
        if not math.isfinite(v):
            raise ValueError("Latitude and longitude must be numbers (e.g. 41.1045).")
        return v

    def start_add(self):
        self.state.add_mode = True
        self.state.edit_id = None
        next_id = int(self.model.points["id"].max()) + 1 if not self.model.points.empty else 1
        self.state.new_name, self.state.new_lat, self.state.new_lon = f"New point {next_id}", "", ""
        self.state.point_error = ""

    def cancel_add(self):
        self.state.add_mode = False
        self.state.point_error = ""

    def add_point(self, name=None, lat=None, lon=None):
        """The values come from the browser at click time; if not given, the state values are used."""
        s = self.state
        try:
            if len(self.model.points) >= MAX_POINTS:
                raise ValueError(f"At most {MAX_POINTS} points can be added.")
            name = self._clean_name(s.new_name if name is None else name)
            lat = self._parse_coord(s.new_lat if lat is None else lat)
            lon = self._parse_coord(s.new_lon if lon is None else lon)
            if not self.model.inside(lat, lon):
                raise ValueError("The location is outside the model domain; pick a place around the campus on the map.")
        except ValueError as exc:
            s.point_error = str(exc)
            return
        pts = self.model.points
        new_id = int(pts["id"].max()) + 1 if not pts.empty else 1
        row = pd.DataFrame([{"id": new_id, "name": name, "lat": lat, "lon": lon}])
        s.add_mode = False
        self._apply_points(pd.concat([pts, row], ignore_index=True) if not pts.empty else row)

    def map_click(self, ox, oy, width, height):
        """Map click in add mode: screen position → terrain (VTK picker) → fills in the latitude/longitude form."""
        if not self.state.add_mode or not width or not height:
            return
        rw, rh = self.plotter.ren_win.GetSize()
        picker = vtkCellPicker()
        picker.SetTolerance(PICK_TOLERANCE)
        picker.PickFromListOn()                                     # terrain only: columns, buildings and the colour layer are ignored
        picker.AddPickList(self.terrain_actor)
        if not picker.Pick(float(ox) * rw / float(width), (float(height) - float(oy)) * rh / float(height), 0.0,
                           self.plotter.renderer):
            self.state.point_error = "The clicked spot is not terrain; click on the map."
            return
        wx, wy, _ = picker.GetPickPosition()
        t = self.terrain
        lat = t.lats[0] + wy / flow3d.M_PER_DEG_LAT
        lon = t.lons[0] + wx / (flow3d.M_PER_DEG_LON_EQ * math.cos(math.radians(t.lat0)))
        self.state.new_lat, self.state.new_lon = f"{lat:.6f}", f"{lon:.6f}"
        self.state.point_error = ""

    def start_rename(self, point_id):
        row = self.model.points[self.model.points["id"] == int(point_id)]
        if row.empty:
            return
        self.state.edit_id, self.state.edit_name = int(point_id), str(row["name"].iloc[0])
        self.state.add_mode = False
        self.state.point_error = ""

    def cancel_rename(self):
        self.state.edit_id = None
        self.state.point_error = ""

    def commit_rename(self, name=None):
        """name arrives with its value at click/Enter time (no race with state synchronisation)."""
        s = self.state
        if s.edit_id is None:
            return
        pid = int(s.edit_id)
        try:
            name = self._clean_name(s.edit_name if name is None else name, exclude_id=pid)
        except ValueError as exc:
            s.point_error = str(exc)
            return
        pts = self.model.points.copy()
        pts.loc[pts["id"] == pid, "name"] = name
        s.edit_id = None
        self._apply_points(pts)

    def delete_point(self, point_id):
        pts = self.model.points
        self.state.edit_id = None
        self._apply_points(pts[pts["id"] != int(point_id)])

    def reset_points(self):
        self.state.edit_id, self.state.add_mode = None, False
        self._apply_points(field.default_points())

    # --- interface ------------------------------------------------------------------------------------
    def _slider(self, key, label, unit, nd, note, assumption, new):
        lo, hi, step = params.get("field.sliders")[key]
        changed = f"Math.abs({key} - baseline.{key}) > {step} / 2"
        with html.Div(classes="row-param", style="margin:8px 0"):
            with html.Div(style="display:flex;justify-content:space-between;align-items:center;gap:6px"):
                html.B(label, style="font-weight:500")
                html.Span(f"{{{{ Number({key}).toLocaleString('en-US', {{minimumFractionDigits:{nd}, maximumFractionDigits:{nd}}}) }}}} {unit}",
                          classes="val", style=(f"{{fontWeight:700, fontVariantNumeric:'tabular-nums', color: {changed} ? '{WARN}' : '{PRIMARY}'}}",))
            v3.VSlider(v_model=(key,), min=lo, max=hi, step=step, hide_details=True, density="compact",
                       color=(f"{changed} ? '{WARN}' : '{PRIMARY}'",), track_color="#cfd9e8",
                       thumb_size=THUMB_PX, classes=f"slider-{key}")
            if note or assumption or new:
                with html.Div(style="font-size:10.5px;color:#6b6a63;margin-top:1px"):
                    if note:
                        html.Span(note + " ")
                    if assumption:
                        v3.VChip("ASSUMPTION", size="x-small", color="#8a4b0f", variant="tonal", classes="mr-1")
                    if new:
                        v3.VChip("new", size="x-small", color="#1b5e20", variant="tonal")

    def _card(self, title, chip=None):
        card = v3.VCard(variant="outlined", classes="mb-3", style="border-color:#e3e2dd")
        with card:
            with v3.VCardTitle(style="font-size:12.5px;font-weight:700;background:#fafaf8;display:flex;"
                                     "justify-content:space-between;align-items:center;padding:9px 12px"):
                html.Span(title)
                if chip:
                    v3.VChip(chip, size="x-small", color=PRIMARY, variant="tonal")
        return card

    def _build_ui(self):
        with VAppLayout(self.server, full_height=True) as layout:
            with v3.VAppBar(color=PRIMARY, density="comfortable", flat=True, height=BAR_H):
                v3.VAppBarTitle(TITLE, style="font-size:17px;font-weight:500")
                v3.VChip("≥10–20 µm · MP/m³", size="small", variant="tonal", classes="mr-2", style="color:#fff")
                v3.VChip("2025", size="small", variant="tonal", classes="mr-3", style="color:#fff")
            with v3.VMain(style="background:#f5f5f3"):
                with html.Div(style=f"display:grid;grid-template-columns:{LEFT_W}px 1fr {RIGHT_W}px;"
                                    f"height:calc(100vh - {BAR_H}px);min-width:0"):
                    self._left()
                    self._center()
                    self._right()
        return layout

    def _left(self):
        with html.Div(style="background:#fff;border-right:1px solid #e3e2dd;overflow:auto;padding:12px 14px"):
            v3.VAlert(v_if=("error",), text=("error",), type="error", variant="tonal", density="compact",
                      classes="mb-3", title="2025 data could not be loaded", style="font-size:12px;overflow-wrap:anywhere")
            with self._card("Scenario"):
                with v3.VCardText(style="padding:8px 12px"):
                    v3.VSelect(v_model=("sel_day",), items=("day_items",), label="Day", density="compact",
                               hide_details=True, classes="mb-2", disabled=("day_items.length === 0",))
                    v3.VSelect(v_model=("sel_hour",), items=("hour_items",), label="Block", density="compact",
                               hide_details=True, classes="mb-2", disabled=("hour_items.length === 0",))
                    v3.VBtn("Load from 2025 data", block=True, color=PRIMARY, classes="mb-2 text-none",
                            click=self.load_block, disabled=("day_items.length === 0",))
                    v3.VBtn("Reset to default", block=True, variant="outlined", color=PRIMARY, classes="text-none",
                            click=self.load_default)
                    v3.VSwitch(v_model=("calibrated",), label="Calibrated with İBB Maslak data", color=PRIMARY,
                               density="compact", hide_details=True, inset=True, classes="mt-2 calib-switch")
                    html.Div("On: background from measured Maslak PM10 and stability sensitivity fitted to Maslak NO2. "
                             "Off: literature parameters only.", style="font-size:10.5px;color:#6b6a63")
            for title, chip, rows in GROUPS:
                with self._card(title, chip):
                    with v3.VCardText(style="padding:4px 12px 8px"):
                        if title == NEW_PARAMS_GROUP:
                            with html.Div(style="margin:8px 0"):
                                with html.Div(style="display:flex;justify-content:space-between"):
                                    html.B("Atmospheric stability", style="font-weight:500")
                                    html.Span("{{ stability_now }} ({{ stability_idx }})", style=f"font-weight:700;color:{PRIMARY}")
                                v3.VSelect(v_model=("stability", self.baseline.stability), items=("stab_items", STABILITY_ITEMS),
                                           density="compact", hide_details=True, classes="mt-1")
                                html.Div("EPA 2000 SRDT by day · Pasquill–Turner at night · Briggs urban σ; fractional at class edges (A=0 … F=5). "
                                         "Calibrated mode moves the class towards D (index used after the arrow).",
                                         style="font-size:10.5px;color:#6b6a63;margin-top:2px")
                                v3.VChip("new", size="x-small", color="#1b5e20", variant="tonal")
                        for row in rows:
                            self._slider(*row)

    def _center(self):
        overlay = "position:absolute;background:#fffffff0;border-radius:6px;box-shadow:0 1px 3px #0002;"
        with html.Div(style="position:relative;overflow:hidden;min-width:0"):
            v3.VProgressLinear(indeterminate=True, color=PRIMARY, v_show=("busy",), absolute=True,
                               style="top:0;z-index:3")
            with html.Div(id="view3d", style="position:absolute;inset:0"):
                view = vtk_widgets.VtkRemoteView(self.plotter.ren_win, interactive_ratio=1, style="width:100%;height:100%")
            self.ctrl.view_update = view.update
            self.ctrl.view_reset = view.reset_camera
            html.Div(v_if="add_mode", id="pick-layer",
                     style="position:absolute;inset:0;z-index:4;cursor:crosshair",
                     click="trigger('map_click', [$event.offsetX, $event.offsetY, "
                           "$event.currentTarget.clientWidth, $event.currentTarget.clientHeight])")
            html.Div("Click on the map to place the point", v_if="add_mode",
                     style=overlay + "top:56px;left:50%;transform:translateX(-50%);padding:6px 12px;font-size:12.5px;"
                                     "font-weight:700;color:#154a8a;z-index:5;pointer-events:none;border:1px solid #9db6d6")
            html.Div(HYPOTHESIS, id="hypothesis",
                     style=overlay + "top:12px;left:12px;border:1px solid #e0b27a;color:#7a3f0c;padding:7px 11px;"
                                     "font-weight:700;font-size:12.5px;z-index:2")
            with html.Div(style=overlay + "top:12px;right:12px;padding:7px 11px;font-size:12px;text-align:right;z-index:2"):
                html.B("{{ when_title }}", style="font-size:15px")
                html.Br()
                html.Span("{{ when_sub }}")
            with html.Div(style=overlay + "left:12px;bottom:12px;padding:8px 11px;font-size:11px;z-index:2"):
                html.B("Airborne MP (true)")
                html.Span(" · MP/m³")
                html.Div(style="width:210px;height:10px;border-radius:3px;margin:5px 0 2px;"
                               f"background:linear-gradient(90deg,{','.join(CMAP)})")
                with html.Div(style="display:flex;justify-content:space-between;width:210px;color:#6b6a63"):
                    html.Span("{{ t }}", v_for="t in legend_ticks")
            with html.Div(style="position:absolute;right:12px;bottom:12px;display:flex;gap:6px;z-index:2"):
                v3.VBtn("↺ Reset view", size="small", classes="text-none", variant="elevated", click=self.reset_camera)
                v3.VBtn("▦ Buildings", size="small", classes="text-none", variant=("show_buildings ? 'elevated' : 'outlined'",),
                        click="show_buildings = !show_buildings")
                v3.VBtn("◉ Points", size="small", classes="text-none", variant=("show_points ? 'elevated' : 'outlined'",),
                        click="show_points = !show_points")

    def _right(self):
        with html.Div(style="background:#fff;border-left:1px solid #e3e2dd;overflow:auto;padding:12px 14px"):
            kpi = "border:1px solid #e3e2dd;border-radius:6px;padding:8px 10px"
            small = "color:#6b6a63;display:block;font-size:11px"
            with html.Div(style="display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-bottom:10px"):
                with html.Div(style=kpi):
                    html.Small("Mean of {{ n_points }} points", style=small)
                    html.B("{{ kpi.mean_true }}", id="kpi-mean", style="font-size:19px")
                    html.Span(" {{ kpi.delta_true }}", style=f"font-size:10.5px;color:{WARN}")
                    html.Small("MP/m³ (true)", style=small)
                with html.Div(style=kpi):
                    html.Small("Measured (sensor)", style=small)
                    html.B("{{ kpi.mean_measured }}", id="kpi-measured", style="font-size:19px")
                    html.Span(" {{ kpi.delta_measured }}", style=f"font-size:10.5px;color:{WARN}")
                    html.Small("pollen share {{ kpi.pollen }}%", style=small)
            with self._card("{{ n_points }} sampling points"):
                with v3.VCardText(style="padding:6px 12px 8px"):
                    v3.VAlert(v_if=("points_note",), text=("points_note",), type="warning", variant="tonal",
                              density="compact", classes="mb-2", style="font-size:11.5px")
                    with html.Table(style="width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px;table-layout:fixed"):
                        with html.Thead():
                            with html.Tr(style="color:#6b6a63;font-size:11px"):
                                html.Th("Point", style="text-align:left;font-weight:500;padding:4px 3px")
                                html.Th("True", style="text-align:right;font-weight:500;padding:4px 3px;width:52px")
                                html.Th("Measured", style="text-align:right;font-weight:500;padding:4px 3px;width:56px")
                                html.Th("", style="width:50px")
                        with html.Tbody():
                            with html.Tr(v_for="r in points_rows", key="r.id", classes="pt-row",
                                         style="border-top:1px solid #f0efeb"):
                                with html.Td(style="padding:5px 3px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap",
                                             v_if="edit_id !== r.id"):
                                    html.Span(style=("{display:'inline-block',width:'9px',height:'9px',borderRadius:'50%',"
                                                     "marginRight:'5px',background:r.color}",))
                                    html.Span("{{ r.name }}", classes="pt-name", __properties=[("title_bind", ":title")],
                                              title_bind="r.name")
                                with html.Td(v_if="edit_id === r.id", colspan=TABLE_COLS, style="padding:4px 0"):
                                    with html.Div(style="display:flex;gap:4px;align-items:center"):
                                        v3.VTextField(v_model=("edit_name",), density="compact", hide_details=True,
                                                      autofocus=True, classes="pt-edit-input", __properties=["maxlength"], maxlength=MAX_NAME_LEN,
                                                      __events=[("keyup_enter", "keyup.enter"), ("keyup_esc", "keyup.esc")],
                                                      keyup_enter=(self.commit_rename, "[edit_name]"),
                                                      keyup_esc=self.cancel_rename)
                                        v3.VBtn("Save", size="small", color=PRIMARY, classes="text-none pt-edit-save",
                                                click=(self.commit_rename, "[edit_name]"))
                                        v3.VBtn("Cancel", size="small", variant="text", classes="text-none",
                                                click=self.cancel_rename)
                                html.Td("{{ r.true }}", v_if="edit_id !== r.id", style="text-align:right;padding:5px 3px")
                                html.Td("{{ r.measured }}{{ r.lod ? ' <LOD' : '' }}", v_if="edit_id !== r.id",
                                        style="text-align:right;padding:5px 3px")
                                with html.Td(v_if="edit_id !== r.id", style="text-align:right;white-space:nowrap"):
                                    v3.VBtn(icon="mdi-pencil", size="x-small", variant="text", density="comfortable",
                                            classes="pt-rename", click=(self.start_rename, "[r.id]"),
                                            __properties=[("aria_label", ":aria-label")],
                                            aria_label="'Rename: ' + r.name")
                                    v3.VBtn(icon="mdi-delete-outline", size="x-small", variant="text", density="comfortable",
                                            color="#8c1d13", classes="pt-delete", click=(self.delete_point, "[r.id]"),
                                            __properties=[("aria_label", ":aria-label")], aria_label="'Delete: ' + r.name")
                    html.Div("No points. You can add one below.", v_if="n_points === 0",
                             style="font-size:12px;color:#6b6a63;padding:6px 0")
                    v3.VAlert(v_if=("point_error",), text=("point_error",), type="error", variant="tonal",
                              density="compact", classes="mt-2 pt-error", style="font-size:12px")
                    with html.Div(v_if="!add_mode", style="display:flex;gap:6px;margin-top:8px"):
                        v3.VBtn("+ Add point", size="small", color=PRIMARY, variant="tonal", classes="text-none pt-add",
                                click=self.start_add, disabled=(f"n_points >= {MAX_POINTS}",))
                        v3.VBtn("Default 9 points", size="small", variant="text", classes="text-none pt-reset",
                                click=self.reset_points)
                    with html.Div(v_if="add_mode", classes="pt-add-form",
                                  style="margin-top:8px;border:1px dashed #9db6d6;border-radius:6px;padding:8px"):
                        html.Div("Click a place on the map or type a latitude/longitude.",
                                 style="font-size:11.5px;color:#154a8a;margin-bottom:6px")
                        v3.VTextField(v_model=("new_name",), label="Name", density="compact", hide_details=True,
                                      classes="mb-2 pt-new-name", __properties=["maxlength"], maxlength=MAX_NAME_LEN)
                        with html.Div(style="display:flex;gap:6px"):
                            v3.VTextField(v_model=("new_lat",), label="Latitude", density="compact", hide_details=True,
                                          classes="pt-new-lat")
                            v3.VTextField(v_model=("new_lon",), label="Longitude", density="compact", hide_details=True,
                                          classes="pt-new-lon")
                        with html.Div(style="display:flex;gap:6px;margin-top:8px"):
                            v3.VBtn("Add", size="small", color=PRIMARY, classes="text-none pt-new-save",
                                    click=(self.add_point, "[new_name, new_lat, new_lon]"))
                            v3.VBtn("Cancel", size="small", variant="text", classes="text-none", click=self.cancel_add)
            with self._card("Background and calibration", chip="{{ calib.calibrated ? 'İBB Maslak data' : 'literature' }}"):
                with v3.VCardText(style="padding:6px 12px 8px;font-size:12px", classes="calib-card"):
                    with html.Div(style="display:flex;justify-content:space-between"):
                        html.Span("Regional background")
                        html.B("{{ calib.background }} MP/m³", classes="calib-bg")
                    with html.Div(v_if="calib.calibrated"):
                        html.Div("PM10 {{ calib.pm10 }} µg/m³ → ×{{ calib.factor }} of the literature "
                                 "{{ calib.literature_bg }} MP/m³ (PM10_ref {{ calib.pm10_ref }} µg/m³)",
                                 style="color:#6b6a63;font-size:11px")
                        html.Div("Source: {{ calib.source }}", classes="calib-source",
                                 style=("{color: calib.measured ? '#1b5e20' : '#8a4b0f', fontSize: '11px', fontWeight: 700}",))
                        html.Div("Stability sensitivity s = {{ calib.sensitivity }} (fitted to Maslak NO2; 1 = literature)",
                                 style="color:#6b6a63;font-size:11px;margin-top:3px")
                    html.Div("Literature parameters: constant background {{ calib.literature_bg }} MP/m³, stability sensitivity 1.",
                             v_if="!calib.calibrated", style="color:#6b6a63;font-size:11px")
                    html.Div("PM10 is not microplastics: only its level relative to the 2023–2024 mean scales the "
                             "background (MODEL_CARD.md §7).", style="color:#6b6a63;font-size:10.5px;margin-top:3px")
            with self._card("Source contributions (campus)"):
                with v3.VCardText(style="padding:6px 12px 8px"):
                    with html.Div(style="display:flex;height:16px;border-radius:3px;overflow:hidden;margin:6px 0 4px"):
                        html.Div(v_for="r in shares_rows", key="r.key", style=("{width: r.pct + '%', background: r.color}",))
                    with html.Div(style="display:flex;flex-wrap:wrap;gap:4px 10px;font-size:11px;color:#6b6a63"):
                        with html.Span(v_for="r in shares_rows", key="r.key"):
                            html.I(style=("{display:'inline-block',width:'9px',height:'9px',borderRadius:'2px',"
                                          "marginRight:'4px',background:r.color}",))
                            html.Span("{{ r.label }} {{ r.pct_txt }}%")
            html.Div("Computed in {{ kpi.elapsed }} s · 25 m grid ({{ kpi.cells }} cells) · LOD {{ kpi.lod }} MP/m³. "
                     "Sourced coefficients and assumptions (ASSUMPTION) are listed in PARAMETERS.md.",
                     style="font-size:10.5px;color:#6b6a63;margin-top:8px;line-height:1.45")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--server", action="store_true", help="do not open the browser automatically")
    ap.add_argument("--data-dir", type=Path, default=io.OUT, help="2025 output folder (contains parquet/)")
    ap.add_argument("--points-file", type=Path, default=io.OUT / POINTS_FILE_NAME,
                    help="point list edited in the interface (JSON)")
    args = ap.parse_args()
    app = App(data_dir=args.data_dir, points_file=args.points_file)
    app.server.start(host=HOST, port=args.port, open_browser=not args.server)


if __name__ == "__main__":
    main()
