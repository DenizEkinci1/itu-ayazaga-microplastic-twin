"""M4 — interface state wiring (no server): slider → field.evaluate → scene and readout panel."""
import itertools

import numpy as np
import pytest
from trame.app import get_server

from twin import app, field, io

_names = itertools.count()


def _make(tmp_points=None, **kw):
    """Tests never touch the real output/ui_points.json: each instance uses a temporary point file."""
    import tempfile
    from pathlib import Path
    points = tmp_points or Path(tempfile.mkdtemp()) / "ui_points.json"
    a = app.App(server=get_server(f"test-app-{next(_names)}", client_type="vue3"), points_file=points, **kw)
    a.state.ready()
    return a


@pytest.fixture(scope="module")
def ui():
    if not (io.OUT / "parquet" / "meteo_points.parquet").exists():
        pytest.skip("no 2025 outputs: run uv run python -m twin.build first")
    return _make()


def test_initial_state(ui):
    s = ui.state
    assert s.error == ""
    assert len(s.points_rows) == 9
    assert s.kpi["mean_true"] and s.kpi["delta_true"] == ""
    assert sum(r["pct"] for r in s.shares_rows) == pytest.approx(100, abs=0.5)
    assert s.when_title == "14 May 2025"
    assert app.HOST == "127.0.0.1"
    assert app.HYPOTHESIS == "Model estimate — testable hypothesis, not a measurement"


def test_scene_matches_result(ui):
    np.testing.assert_allclose(ui.field_grid["mp"], ui.result.true.ravel(order="F"))
    assert ui.columns_actor is not None


def test_slider_updates_field_and_readout(ui):
    before_kpi, before_field = ui.state.kpi["mean_true"], ui.field_grid["mp"].copy()
    ui.state.speed_kmh = 80
    ui.state.flush()
    assert ui.state.kpi["mean_true"] != before_kpi
    assert ui.state.kpi["delta_true"].startswith("−")
    assert not np.allclose(ui.field_grid["mp"], before_field)
    ui.load_default()
    assert ui.state.kpi["mean_true"] == before_kpi


def test_pollen_changes_only_measured_readout(ui):
    t0, m0 = ui.state.kpi["mean_true"], ui.state.kpi["mean_measured"]
    ui.state.pollen_m3 = 800
    ui.state.flush()
    assert ui.state.kpi["mean_true"] == t0
    assert ui.state.kpi["mean_measured"] != m0
    ui.load_default()


def test_stability_override(ui):
    ui.state.stability = "F"
    ui.state.flush()
    assert ui.state.stability_now == "F"
    assert "stability F" in ui.state.when_sub
    ui.load_default()
    assert ui.state.stability_now == field.stability_class(ui.baseline)


def test_load_other_block(ui):
    ui.state.sel_day, ui.state.sel_hour = "2025-12-03", 0
    ui.load_block()
    assert ui.state.when_title == "3 December 2025"
    assert ui.baseline.label == "2025-12-03 00:00"
    ui.load_default()


def test_layer_toggles_follow_state(ui):
    ui.state.show_buildings, ui.state.show_points = False, False
    ui.state.flush()
    assert not any(a.GetVisibility() for a in ui.building_actors)
    assert not ui.columns_actor.GetVisibility()
    ui.state.show_buildings, ui.state.show_points = True, True
    ui.state.flush()
    assert all(a.GetVisibility() for a in ui.building_actors) and ui.columns_actor.GetVisibility()


def test_camera_reset_is_idempotent(ui):
    ui.reset_camera()
    first = (ui.plotter.camera.position, ui.plotter.camera.GetViewAngle())
    ui.plotter.camera.azimuth = 40
    ui.reset_camera()
    ui.reset_camera()
    np.testing.assert_allclose(ui.plotter.camera.position, first[0])
    assert ui.plotter.camera.GetViewAngle() == pytest.approx(first[1])


def test_block_load_evaluates_once(ui, monkeypatch):
    calls = []
    orig = ui.model.evaluate
    monkeypatch.setattr(ui.model, "evaluate", lambda s: calls.append(s) or orig(s))
    ui.state.sel_day, ui.state.sel_hour = "2025-10-07", 12
    ui.load_block()
    assert len(calls) == 2                      # scenario + new reference (base of the percent change)
    ui.load_default()


def test_missing_data_shows_error_and_stays_usable(tmp_path):
    a = _make(data_dir=tmp_path)
    assert "2025 tables were not found" in a.state.error and "twin.build" in a.state.error
    assert a.state.day_items == [] and a.state.sel_day is None
    assert a.baseline.pollen_m3 == 0.0
    before = a.state.kpi["mean_true"]
    a.state.main_traffic_veh_h = 7000
    a.state.flush()
    assert a.state.kpi["mean_true"] != before


def test_partial_data_without_default_block(tmp_path):
    """Tables exist but the default block does not → no-data mode, consistent state, Reset to default works."""
    (tmp_path / "parquet").mkdir()
    for name in app.TABLES:
        df = io.read(name)
        df[df["block_start"].dt.month >= 10].to_parquet(tmp_path / "parquet" / f"{name}.parquet", index=False)
    a = _make(data_dir=tmp_path)
    assert "default block" in a.state.error
    assert a.tables is None and a.blocks == []
    a.load_default()
    assert a.state.kpi["mean_true"]


def test_client_input_is_validated(ui):
    """Invalid values in the client state never reach the model (no silent callback failure)."""
    ui.state.stability = "Z"
    ui.state.speed_kmh = "abc"
    ui.state.wind_ms = float("nan")
    ui.state.population = 1e9
    ui.state.flush()
    scn = ui.scenario()
    assert scn.stability == field.AUTO
    assert scn.speed_kmh == ui.baseline.speed_kmh and scn.wind_ms == ui.baseline.wind_ms
    assert scn.population == app.params.get("field.sliders")["population"][1]
    assert ui.state.stability_now == field.stability_class(scn)
    ui.load_default()


# --- add / rename / delete points ------------------------------------------------------------
def _fresh(tmp_path):
    if not (io.OUT / "parquet" / "meteo_points.parquet").exists():
        pytest.skip("no 2025 outputs")
    return _make(tmp_points=tmp_path / "ui_points.json")


def test_points_crud_and_persistence(tmp_path):
    a = _fresh(tmp_path)
    a.start_add()
    a.add_point("Stadium", "41,1014", "29.0235")                     # a decimal comma is accepted
    assert a.state.point_error == "" and a.state.n_points == 10
    new_id = int(a.model.points["id"].max())
    assert a.state.points_rows[-1]["name"] == "Stadium"
    a.start_rename(new_id)
    a.commit_rename("  İTÜ   Stadium ")                           # whitespace is normalised
    assert a.state.points_rows[-1]["name"] == "İTÜ Stadium" and a.state.edit_id is None
    a.delete_point(8)                                                # Pond
    assert "Pond (Gölet)" not in [r["name"] for r in a.state.points_rows] and a.state.n_points == 9
    b = _make(tmp_points=tmp_path / "ui_points.json")                # reopening: the saved list is kept
    assert [r["name"] for r in b.state.points_rows] == [r["name"] for r in a.state.points_rows]
    b.reset_points()
    assert b.state.n_points == 9 and "Pond (Gölet)" in [r["name"] for r in b.state.points_rows]


@pytest.mark.parametrize("name, lat, lon, message", [
    ("", "41.104", "29.025", "cannot be empty"),
    ("arı gate", "41.104", "29.025", "already exists"),
    ("X" * 41, "41.104", "29.025", "at most 40"),
    ("Far away", "40.99", "29.025", "outside the model domain"),
    ("Invalid", "forty-one", "29.025", "must be numbers"),
    ("Infinite", "inf", "29.025", "must be numbers"),
])
def test_add_point_validation(tmp_path, name, lat, lon, message):
    a = _fresh(tmp_path)
    a.start_add()
    a.add_point(name, lat, lon)
    assert message in a.state.point_error
    assert a.state.n_points == 9 and a.state.add_mode


def test_rename_rejects_duplicate_and_keeps_editing(tmp_path):
    a = _fresh(tmp_path)
    a.start_rename(2)
    a.commit_rename("Pond (Gölet)")
    assert "already exists" in a.state.point_error and a.state.edit_id == 2
    a.commit_rename("ARI GATE")                                     # the upper-case form of its own name is allowed
    assert a.state.point_error == "" and a.state.points_rows[1]["name"] == "ARI GATE"


def test_empty_point_list(tmp_path):
    a = _fresh(tmp_path)
    for pid in list(a.model.points["id"]):
        a.delete_point(pid)
    assert a.state.n_points == 0 and a.state.kpi["mean_true"] == "—" and a.columns_actor is None
    a.state.speed_kmh = 90
    a.state.flush()                                                 # the model also runs without points
    assert a.state.kpi["mean_true"] == "—"


def test_corrupt_points_file_falls_back(tmp_path):
    (tmp_path / "ui_points.json").write_text("{bozuk", encoding="utf-8")
    a = _fresh(tmp_path)
    assert a.state.n_points == 9 and "could not be read" in a.state.points_note


def test_map_click_picks_terrain_location(tmp_path):
    """A known location is projected to the screen and clicked → the same latitude/longitude (≤ 15 m) comes back."""
    import math
    from vtkmodules.vtkRenderingCore import vtkCoordinate
    a = _fresh(tmp_path)
    a.plotter.render()
    t, ren = a.terrain, a.plotter.renderer
    rw, rh = a.plotter.ren_win.GetSize()
    for lat, lon in [(41.10831, 29.02221), (41.10200, 29.02470), (41.10350, 29.02182)]:
        x, y = t.to_xy(lat, lon)
        z = float(t.sample(t.h, np.array([x]), np.array([y]))[0]) * t.v_exag
        c = vtkCoordinate()
        c.SetCoordinateSystemToWorld()
        c.SetValue(float(x), float(y), z)
        dx, dy = c.GetComputedDoubleDisplayValue(ren)
        a.start_add()
        a.map_click(dx, rh - dy, rw, rh)
        la, lo = float(a.state.new_lat), float(a.state.new_lon)
        err = math.hypot((la - lat) * 110540, (lo - lon) * 111320 * math.cos(math.radians(lat)))
        assert err < 15, (lat, lon, err)
    a.cancel_add()
    a.map_click(10, 10, 100, 100)                                   # ignored outside the add mode
    assert a.state.add_mode is False


def test_number_format_is_english():
    """Decision Lock: the interface uses the English number format (dot decimal, comma thousands)."""
    assert app._fmt(3.6912, 2) == "3.69"
    assert app._fmt(12345.6, 1) == "12,345.6"
