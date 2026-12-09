"""M2 — spatial layers of the field model: structure, physical ranges, cache."""
import numpy as np
import pytest

from twin import layers, params

POINT = {p["name"]: p for p in params.get("points")}
ARI, POND, LIBRARY = "Arı Gate", "Pond (Gölet)", "Library / café / sports hall"


@pytest.fixture(scope="module")
def lay():
    return layers.load()


def _cell(lay, name):
    p = POINT[name]
    x, y = lay.to_xy(p["lat"], p["lon"])
    return int(y // lay.cell), int(x // lay.cell)


def _near(grid, j, i, r=2):
    return grid[max(j - r, 0):j + r + 1, max(i - r, 0):i + r + 1]


def test_grid_geometry(lay):
    assert lay.cell == pytest.approx(params.get("field.grid_cell_m"))
    b = params.get("video.bbox")
    assert b["west"] < lay.lon[0] < lay.lon[-1] < b["east"]
    assert b["south"] < lay.lat[0] < lay.lat[-1] < b["north"]
    for name in ("road_main", "road_campus", "stopgo", "canopy", "pond", "lambda_p", "activity", "elevation"):
        assert getattr(lay, name).shape == lay.shape, name


def test_roads(lay):
    j, i = _cell(lay, ARI)
    assert _near(lay.road_main, j, i).max() > lay.cell, "no Büyükdere main-road cell in front of Arı Gate"
    assert lay.road_campus[lay.in_campus == 0].sum() < 0.02 * lay.road_campus.sum(), "campus road outside the campus (boundary cells only)"
    assert lay.road_campus.sum() > lay.road_main.sum()


def test_stopgo_and_pond(lay):
    assert 0 < lay.stopgo.mean() < 1
    j, i = _cell(lay, POND)
    assert _near(lay.pond, j, i).max() >= 0.9
    assert lay.pond.sum() * lay.cell ** 2 == pytest.approx(params.get("pond.area_m2"), rel=0.5)
    assert np.all((lay.canopy >= 0) & (lay.canopy <= 1) & (lay.canopy + lay.pond <= 1 + 1e-9))


def test_morphology_physical_range(lay):
    assert np.all((lay.lambda_p >= 0) & (lay.lambda_p <= 1))
    assert np.all(lay.lambda_f >= 0)
    built = lay.lambda_p > 0.05
    assert np.all(lay.lambda_f[built] > 0), "λf is defined in the same cells as λp"
    d, z0, lp = layers.displacement_roughness(lay)
    H = lay.height[built]
    assert np.all((d[built] >= 0) & (d[built] < H)), "d/H ∈ [0, 1)"
    z0_floor = params.get("flow3d.z0_m")["canopy"]
    assert np.all(z0[built] > 0) and np.all(z0[built] <= np.maximum(0.5 * H, z0_floor)), "z0/H within the Macdonald range (≤ 0.5 for λf ≤ 0.7; ground z0 floor excluded)"
    assert lp.max() <= params.get("field.morphology.lambda_p_max")


def test_macdonald_reference_values():
    """Macdonald 1998 d/H: λp = 0 → 0, λp → 1 → 1; with α = 4.43, λp = 0.25 → d/H = 1 − 0.75·4.43^(−0.25) ≈ 0.483."""
    alpha = params.get("field.morphology.macdonald")["alpha"]
    dh = lambda lp: 1 + (lp - 1) * alpha ** (-lp)
    assert dh(0.0) == pytest.approx(0.0)
    assert dh(1.0) == pytest.approx(1.0)
    assert dh(0.25) == pytest.approx(0.483, abs=0.001)


def test_wind_ratio_decreases_with_density(lay):
    r1 = layers.wind_ratio(lay, 1.0)
    r2 = layers.wind_ratio(lay, 1.5)
    built = lay.lambda_p > 0.05
    assert np.all(r1 >= params.get("field.morphology.min_ratio"))
    assert np.median(r2[built] / r1[built]) < 1, "the local wind must drop as the building density rises"
    open_cells = (lay.lambda_p == 0) & (lay.canopy < 0.05)
    assert np.median(r1[open_cells] / lay.speedup[open_cells]) == pytest.approx(1.0, abs=0.01)


def test_activity_peaks_at_library(lay):
    assert lay.activity.sum() == pytest.approx(1.0)
    assert lay.activity[lay.in_campus == 0].sum() == 0
    j, i = _cell(lay, LIBRARY)
    assert _near(lay.activity, j, i).max() > np.percentile(lay.activity[lay.in_campus == 1], 95)


def test_cache_roundtrip(lay):
    again = layers.load()
    for name in ("road_main", "lambda_p", "activity", "pond"):
        np.testing.assert_array_equal(getattr(again, name), getattr(lay, name))
    assert layers.CACHE.exists()


@pytest.mark.parametrize("damage", ["empty", "not_zip", "truncated_half", "truncated_100"])
def test_corrupt_cache_is_rebuilt(lay, tmp_path, monkeypatch, damage):
    good = layers.CACHE.read_bytes()
    bad = tmp_path / "layers.npz"
    bad.write_bytes({"empty": b"", "not_zip": b"not a zip", "truncated_half": good[:len(good) // 2],
                     "truncated_100": good[:100]}[damage])
    monkeypatch.setattr(layers, "CACHE", bad)
    again = layers.load()
    np.testing.assert_array_equal(again.road_main, lay.road_main)
    assert not list(tmp_path.glob("*.tmp.npz"))
