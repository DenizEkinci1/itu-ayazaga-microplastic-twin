"""M4 — real-browser end-to-end tests (playwright + local Google Chrome): the twin.app server on 127.0.0.1.

Coverage: start-up and hypothesis label, slider → 3-D image pixel difference + readout panel, 'Load from 2025 data',
no-data error state, console/page errors, no horizontal overflow at 1440 and 1280 px.
Evidence: screenshots and a summary JSON are written to E2E_ARTIFACT_DIR if set (otherwise to the pytest tmp dir).
"""
import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from twin import app, background, io, params

pw = pytest.importorskip("playwright.sync_api")

ROOT = Path(__file__).resolve().parent.parent
START_TIMEOUT_S = 60
UI_TIMEOUT_MS = 30_000
VIEWPORTS = [(1440, 900), (1280, 800)]
# the trame client probes the launcher at start-up (POST /paraview/ → 405); framework behaviour, not an app error
KNOWN_FRAMEWORK_ERRORS = ("405 (Method Not Allowed)",)


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _serve(*extra):
    port = _free_port()
    proc = subprocess.Popen([sys.executable, "-m", "twin.app", "--server", "--port", str(port), *extra],
                            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{port}/"
    t0 = time.time()
    while time.time() - t0 < START_TIMEOUT_S:
        try:
            urllib.request.urlopen(url, timeout=1)
            return proc, url
        except OSError:
            if proc.poll() is not None:
                raise RuntimeError(proc.stdout.read().decode())
            time.sleep(0.5)
    proc.kill()
    raise TimeoutError("twin.app did not start")


@pytest.fixture(scope="module")
def artifacts(tmp_path_factory):
    root = os.environ.get("E2E_ARTIFACT_DIR")
    out = Path(root) / "E2E1" if root else tmp_path_factory.mktemp("e2e")
    out.mkdir(parents=True, exist_ok=True)
    return out


@pytest.fixture(scope="module")
def browser():
    with pw.sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        yield b
        b.close()


def _open(browser, url, size):
    page = browser.new_page(viewport={"width": size[0], "height": size[1]})
    errors = []
    page.on("console", lambda m: m.type == "error" and errors.append(m.text))
    page.on("pageerror", lambda e: errors.append(str(e)))
    page.goto(url)
    page.get_by_text(app.HYPOTHESIS).wait_for(timeout=UI_TIMEOUT_MS)
    page.wait_for_function("document.querySelector('#kpi-mean') && document.querySelector('#kpi-mean').textContent.trim().length > 0",
                           timeout=UI_TIMEOUT_MS)
    page.wait_for_timeout(1500)                       # first frame of the remote image
    return page, errors


def _view_png(page, path: Path) -> np.ndarray:
    box = page.locator("#view3d").bounding_box()
    page.screenshot(path=str(path), clip=box)
    return np.asarray(Image.open(path).convert("RGB"), dtype=float)


def _record_proof(artifacts: Path, key: str, entry: dict) -> None:
    """Adds the scenario summary and the sha256 digests of the screenshots to artifacts/e2e_summary.json."""
    summary = artifacts / "e2e_summary.json"
    data = json.loads(summary.read_text(encoding="utf-8")) if summary.exists() else {}
    shots = {p.name: "sha256:" + hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(artifacts.glob("*.png"))}
    data[key] = {**entry, "screenshots": shots}
    summary.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


def _app_errors(errors):
    return [e for e in errors if not any(k in e for k in KNOWN_FRAMEWORK_ERRORS)]


@pytest.fixture(scope="module")
def server(tmp_path_factory):
    if not (io.OUT / "parquet" / "meteo_points.parquet").exists():
        pytest.skip("no 2025 outputs: run uv run python -m twin.build first")
    points = tmp_path_factory.mktemp("points") / "ui_points.json"      # do not touch the real output/ui_points.json
    proc, url = _serve("--points-file", str(points))
    yield url
    proc.terminate()
    proc.wait(timeout=10)


def test_slider_updates_view_and_readout(server, browser, artifacts):
    page, errors = _open(browser, server, VIEWPORTS[0])
    before_img = _view_png(page, artifacts / "e2e_1440_default.png")
    before = page.locator("#kpi-mean").text_content()
    thumb = page.locator(".slider-speed_kmh [role='slider']").first
    thumb.focus()
    thumb.press("End")
    page.wait_for_function(f"document.querySelector('#kpi-mean').textContent.trim() !== {json.dumps(before.strip())}",
                           timeout=UI_TIMEOUT_MS)
    page.wait_for_timeout(1500)
    after = page.locator("#kpi-mean").text_content()
    after_img = _view_png(page, artifacts / "e2e_1440_speed100.png")
    page.screenshot(path=str(artifacts / "e2e_1440_full_changed.png"))
    diff = float(np.abs(after_img - before_img).mean())
    page.get_by_role("button", name="Load from 2025 data").click()
    page.wait_for_function(f"document.querySelector('#kpi-mean').textContent.trim() === {json.dumps(before.strip())}",
                           timeout=UI_TIMEOUT_MS)
    overflow = page.evaluate("document.scrollingElement.scrollWidth - innerWidth")
    (artifacts / "e2e_slider.json").write_text(json.dumps({
        "kpi_before": before, "kpi_after_speed_100": after, "view_mean_abs_pixel_diff": diff,
        "horizontal_overflow_px_1440": overflow, "console_errors": errors}, ensure_ascii=False, indent=1))
    assert after != before
    assert diff > 0.5, "the 3-D image did not change after the slider"
    assert overflow <= 0
    assert _app_errors(errors) == []
    _record_proof(artifacts, "slider_1440", {"kpi_before": before, "kpi_after_speed_100": after,
                                             "view_mean_abs_pixel_diff": diff, "overflow_px": overflow,
                                             "console_errors": errors, "result": "PASS"})
    page.close()


def test_calibration_switch(server, browser, artifacts):
    """Calibrated (default) shows the measured Maslak PM10 as the background source; switching it off returns to
    the literature background and changes the readout; switching it on again restores the default."""
    page, errors = _open(browser, server, VIEWPORTS[0])
    card = page.locator(".calib-card")
    assert f"Source: {background.SOURCE_MEASURED}\n" in card.inner_text() + "\n"
    calibrated_bg = page.locator(".calib-bg").inner_text()
    lit = params.get("microplastics.background")
    page.locator(".calib-switch input").click()
    page.wait_for_function("document.querySelector('.calib-card').innerText.includes('Literature parameters')",
                           timeout=UI_TIMEOUT_MS)
    literature_bg = page.locator(".calib-bg").inner_text()
    page.locator(".calib-switch input").click()
    page.wait_for_function(f"document.querySelector('.calib-bg').innerText === {json.dumps(calibrated_bg)}",
                           timeout=UI_TIMEOUT_MS)
    _record_proof(artifacts, "calibration_switch", {"calibrated_background": calibrated_bg,
                                                    "literature_background": literature_bg,
                                                    "console_errors": errors, "result": "PASS"})
    assert literature_bg == f"{lit:.2f} MP/m³" and calibrated_bg != literature_bg
    assert _app_errors(errors) == []
    page.close()


def test_layer_toggle_and_camera_reset(server, browser, artifacts):
    """The buildings button changes the image in one click; after a drag, 'Reset view' returns to the initial view."""
    page, errors = _open(browser, server, VIEWPORTS[0])
    base = _view_png(page, artifacts / "e2e_toggle_base.png")
    page.get_by_role("button", name="▦ Buildings").click()
    page.wait_for_timeout(1500)
    hidden = _view_png(page, artifacts / "e2e_toggle_nobuildings.png")
    page.get_by_role("button", name="▦ Buildings").click()
    page.wait_for_timeout(1500)
    box = page.locator("#view3d").bounding_box()
    cx, cy = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    page.mouse.move(cx, cy)
    page.mouse.down()
    page.mouse.move(cx + 150, cy + 40, steps=10)
    page.mouse.up()
    page.wait_for_timeout(1500)
    page.get_by_role("button", name="↺ Reset view").click()
    page.wait_for_timeout(1500)
    reset = _view_png(page, artifacts / "e2e_camera_reset.png")
    d_hide, d_reset = float(np.abs(hidden - base).mean()), float(np.abs(reset - base).mean())
    _record_proof(artifacts, "toggle_reset_1440", {"buildings_hidden_diff": d_hide, "reset_vs_initial_diff": d_reset,
                                                   "console_errors": errors, "result": "PASS"})
    assert d_hide > 2.0, "the buildings button did not change the image"
    assert d_reset < 1.0, "the view reset did not return to the initial view"
    assert _app_errors(errors) == []
    page.close()


def test_1280_layout_no_overflow(server, browser, artifacts):
    page, errors = _open(browser, server, VIEWPORTS[1])
    page.screenshot(path=str(artifacts / "e2e_1280_default.png"))
    assert page.evaluate("document.scrollingElement.scrollWidth - innerWidth") <= 0
    assert page.get_by_text(app.HYPOTHESIS).is_visible()
    assert page.locator("text=9 sampling points").is_visible()
    assert _app_errors(errors) == []
    _record_proof(artifacts, "layout_1280", {"overflow_px": 0, "console_errors": errors, "result": "PASS"})
    page.close()


def test_points_add_rename_delete_in_browser(server, browser, artifacts):
    """Add a point by clicking the map, rename it with Enter, delete one; the list is kept after a page reload."""
    page, errors = _open(browser, server, VIEWPORTS[0])
    rows = page.locator("tr.pt-row")
    assert rows.count() == 9
    page.locator(".pt-add").click()
    page.locator("#pick-layer").wait_for(timeout=UI_TIMEOUT_MS)
    box = page.locator("#pick-layer").bounding_box()
    page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
    page.wait_for_function("document.querySelector('.pt-new-lat input').value.length > 0", timeout=UI_TIMEOUT_MS)
    lat = float(page.locator(".pt-new-lat input").input_value())
    lon = float(page.locator(".pt-new-lon input").input_value())
    page.locator(".pt-new-name input").fill("Centre test")
    page.locator(".pt-new-save").click()
    page.wait_for_function("document.querySelectorAll('tr.pt-row').length === 10", timeout=UI_TIMEOUT_MS)
    page.wait_for_timeout(1000)
    page.screenshot(path=str(artifacts / "e2e_points_added.png"))
    page.get_by_role("button", name="Rename: Centre test").click()
    edit = page.locator(".pt-edit-input input")
    edit.fill("Centre station")
    edit.press("Enter")
    page.wait_for_function("[...document.querySelectorAll('.pt-name')].some(e => e.textContent === 'Centre station')",
                           timeout=UI_TIMEOUT_MS)
    page.get_by_role("button", name="Delete: Pond (Gölet)").click()
    page.wait_for_function("document.querySelectorAll('tr.pt-row').length === 9", timeout=UI_TIMEOUT_MS)
    page.reload()
    page.get_by_text(app.HYPOTHESIS).wait_for(timeout=UI_TIMEOUT_MS)
    page.wait_for_function("document.querySelectorAll('tr.pt-row').length === 9", timeout=UI_TIMEOUT_MS)
    names = page.locator(".pt-name").all_text_contents()
    kpi_label = page.get_by_text("Mean of 9 points").count()
    page.locator(".pt-reset").click()                               # back to the defaults for the following tests
    page.wait_for_function("[...document.querySelectorAll('.pt-name')].some(e => e.textContent === 'Pond (Gölet)')",
                           timeout=UI_TIMEOUT_MS)
    _record_proof(artifacts, "points_crud_1440", {"picked_lat": lat, "picked_lon": lon, "names_after_reload": names,
                                                  "console_errors": errors, "result": "PASS"})
    assert 41.0975 < lat < 41.111 and 29.012 < lon < 29.0385, "the clicked location is inside the model domain"
    assert "Centre station" in names and "Pond (Gölet)" not in names
    assert kpi_label == 1
    assert _app_errors(errors) == []
    page.close()


def test_missing_data_error_state(browser, artifacts, tmp_path):
    proc, url = _serve("--data-dir", str(tmp_path), "--points-file", str(tmp_path / "ui_points.json"))
    try:
        page, errors = _open(browser, url, VIEWPORTS[1])
        page.get_by_text("2025 data could not be loaded").first.wait_for(timeout=UI_TIMEOUT_MS)
        page.screenshot(path=str(artifacts / "e2e_1280_error.png"))
        before = page.locator("#kpi-mean").text_content()
        thumb = page.locator(".slider-main_traffic_veh_h [role='slider']").first
        thumb.focus()
        thumb.press("End")
        page.wait_for_function(f"document.querySelector('#kpi-mean').textContent.trim() !== {json.dumps(before.strip())}",
                               timeout=UI_TIMEOUT_MS)
        assert page.get_by_role("button", name="Load from 2025 data").is_disabled()
        assert _app_errors(errors) == []
        _record_proof(artifacts, "missing_data_1280", {"error_alert": True, "slider_works": True,
                                                       "console_errors": errors, "result": "PASS"})
        page.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
