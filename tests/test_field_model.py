"""M3 — field model: directions/ratios of the 6 new parameters, speed, 2025 level and ranking agreement."""
from dataclasses import replace

import numpy as np
import pytest

from twin import field, io, params

TABLES = ("meteo_points", "traffic_mainroad", "campus_population", "campus_vehicles", "pond_water")
ARI, POND = "Arı Gate", "Pond (Gölet)"
BLOCK_STRIDE = 5                          # 2025 level test: every 5th block (coprime with 6 → every hour block)


@pytest.fixture(scope="module")
def data2025(request):
    try:
        return {n: io.read(n) for n in TABLES}
    except FileNotFoundError:
        return request.getfixturevalue("tables")


@pytest.fixture(scope="module")
def model():
    return field.Model()


@pytest.fixture(scope="module")
def base(data2025):
    return field.default_scenario(data2025)


def _local(r):
    return sum(v for v in r.sources.values())


# --- vehicle speed and stop-and-go ----------------------------------------------------------------------
def test_speed_factor_emep():
    assert field.speed_factor(30) == pytest.approx(1.39)
    assert field.speed_factor(80) == pytest.approx(1.0, abs=0.002)
    assert field.speed_factor(120) == pytest.approx(0.902)


def test_speed_30_to_80_scales_traffic(model, base):
    slow = model.evaluate(replace(base, speed_kmh=30)).sources["traffic"].sum()
    fast = model.evaluate(replace(base, speed_kmh=80)).sources["traffic"].sum()
    assert slow / fast == pytest.approx(1.39 / field.speed_factor(80), rel=1e-6)


def test_stop_go_raises_traffic_near_hotspots(model, base):
    a = model.evaluate(replace(base, stop_go=1.0)).sources["traffic"]
    b = model.evaluate(replace(base, stop_go=3.0)).sources["traffic"]
    assert b.sum() > a.sum()
    assert np.all(b >= a - 1e-12)


# --- atmospheric stability ----------------------------------------------------------------------
@pytest.mark.parametrize("solar, cloud, wind, expected", [
    (1000, 0, 1.0, "A"), (500, 0, 2.5, "C"), (100, 50, 4.0, "D"),     # SRDT daytime
    (0, 20, 1.5, "F"), (0, 20, 4.0, "E"), (0, 80, 4.0, "D"),           # Turner night
])
def test_stability_tables(base, solar, cloud, wind, expected):
    assert field.stability_class(replace(base, solar_w_m2=solar, cloud_pct=cloud, wind_ms=wind)) == expected


def test_stability_order_F_D_A(model, base):
    c = {k: _local(model.evaluate(replace(base, stability=k)))[model._campus].mean() for k in "ADF"}
    assert c["F"] > c["D"] > c["A"]


# --- urban morphology -------------------------------------------------------------------------
def test_density_lowers_wind_and_raises_concentration(model, base):
    lo, hi = model.evaluate(replace(base, density_scale=1.0)), model.evaluate(replace(base, density_scale=1.6))
    assert model.wind_ratio(1.6)[model._campus].mean() < model.wind_ratio(1.0)[model._campus].mean()
    assert _local(hi)[model._campus].mean() > _local(lo)[model._campus].mean()


# --- antecedent dry period and wash-off -------------------------------------------------------------------
def test_dry_days_rise_and_saturate(model, base):
    f = {d: model.evaluate(replace(base, dry_days=d, precip_mm_h=0.0)).sources["road_dust"].sum() for d in (1, 7, 14, 21)}
    assert f[1] < f[7] < f[14] < f[21]
    assert f[14] - f[7] > f[21] - f[14], "concave build-up"
    assert f[21] / f[14] < 1.1, "approaching saturation"


def test_washoff_capacity_factor():
    assert field.washoff_fraction(0.0) == 0.0
    assert field.washoff_fraction(60.0) <= 0.5
    assert field.washoff_fraction(40.0) == pytest.approx(0.5 * (1 - np.exp(-0.0008 * 40 * 240)))
    assert field.washoff_fraction(5.0) < field.washoff_fraction(20.0)


def test_rain_washes_out(model, base):
    dry = model.evaluate(replace(base, precip_mm_h=0.0))
    wet = model.evaluate(replace(base, precip_mm_h=5.0))
    assert wet.sources["road_dust"].sum() < dry.sources["road_dust"].sum()
    assert wet.campus_mean_true < dry.campus_mean_true
    assert wet.background < dry.background


# --- pond water–air exchange ---------------------------------------------------------------------
def test_pond_flux_negligible_low_wind_no_rain(model, base):
    r = model.evaluate(replace(base, wind_ms=1.5, precip_mm_h=0.0))
    assert r.shares["pond"] < 0.01
    assert field.whitecap(8.0) / field.whitecap(2.0) == pytest.approx(4 ** 3.41, rel=1e-6)


def test_pond_flux_grows_with_wind_and_scale(model, base):
    calm = model.evaluate(replace(base, wind_ms=2.0, pond_flux_scale=1000)).sources["pond"].sum()
    windy = model.evaluate(replace(base, wind_ms=8.0, pond_flux_scale=1000)).sources["pond"].sum()
    assert windy > calm > 0


# --- pollen confusion ---------------------------------------------------------------------------
def test_pollen_changes_only_measured(model, base):
    a = model.evaluate(replace(base, pollen_m3=0.0))
    b = model.evaluate(replace(base, pollen_m3=300.0, false_positive_rate=0.02))
    np.testing.assert_allclose(b.true, a.true)
    np.testing.assert_allclose(b.measured - b.true, 300.0 * 0.02)
    assert np.allclose(a.measured, a.true)


# --- performance and output structure -----------------------------------------------------------------
def test_evaluation_under_300ms_even_with_new_kernel(model, base):
    for k, direction in enumerate((10.0, 130.0, 250.0)):
        r = model.evaluate(replace(base, wind_dir_deg=direction, wind_ms=2.0 + k))
        assert r.elapsed_s <= 0.3


def test_result_structure(model, base):
    r = model.evaluate(base)
    assert r.true.shape == model.lay.shape
    assert len(r.points) == len(params.get("points"))
    assert sum(r.shares.values()) == pytest.approx(1.0)
    assert np.all(r.true >= r.background - 1e-12)
    assert field.lod_mp_m3() == pytest.approx(3 * np.sqrt(0.5) / (0.48 * 4 * 0.8))


def test_fallback_scenario_without_data(model):
    r = model.evaluate(field.fallback_scenario())
    assert np.isfinite(r.true).all() and r.campus_mean_true > 0


# --- level and ranking in the default 2025 scenarios --------------------------------------------
def test_2025_levels_and_ranking(model, data2025):
    blocks = field.block_starts(data2025)[::BLOCK_STRIDE]
    rows = [model.evaluate(field.from_2025(b, data2025)).points.set_index("name")["mp_true"] for b in blocks]
    means = np.mean(rows, axis=0)
    names = rows[0].index
    assert 1.0 <= means.mean() <= 10.0
    assert names[means.argmax()] == ARI
    assert names[means.argmin()] == POND


def test_kernel_points_downwind(model):
    """With wind from the north (0°) the area 100 m south of the source is affected, the north is not; lateral fall-off with σy."""
    k = model._kernel(3.0, 3.0, 0.0, 0.0)                       # class D (index 3)
    ny, nx = model.lay.shape
    cy, cx = ny - 1, nx - 1
    steps = int(100 / model.lay.cell)
    assert k[cy - steps, cx] > 0
    assert k[cy + steps, cx] == 0
    assert k[cy - steps, cx] > k[cy - steps, cx + 2] > 0


def test_kernel_cache_is_order_independent(base):
    """The cache key is rounded and the kernel is built from the same rounded inputs (evaluation order does not change the result)."""
    a = replace(base, wind_ms=3.8651, wind_dir_deg=48.54)       # both round to the key (3.87, 48.5)
    b = replace(base, wind_ms=3.8699, wind_dir_deg=48.46)
    m1, m2 = field.Model(), field.Model()
    m1.evaluate(a)
    np.testing.assert_array_equal(m1.evaluate(b).true, m2.evaluate(b).true)



# --- consistency: wind and stability are continuous -------------------------------------------------
def test_wind_increase_never_jumps_up(model, base):
    """No artificial jumps at the stability class edges (2, 3, 5, 6 m/s): increase ≤ 0.5% per 0.1 m/s step."""
    vals = [model.evaluate(replace(base, wind_ms=u / 10)).points["mp_true"].mean() for u in range(5, 101)]
    rel = np.diff(vals) / np.array(vals[:-1])
    assert rel.max() <= 0.005
    assert vals[-1] < vals[0] / 2, "dilution from 0.5 to 10 m/s wind"


def test_stability_index_matches_table_at_bin_centres(base):
    st = params.load()["field"]["stability"]
    for w, row in zip(st["wind_bin_centers_ms"]["value"], st["day_table"]["value"]):
        for sol, cls in zip(st["solar_bin_centers_w_m2"]["value"], row):
            assert field.stability_index(replace(base, wind_ms=w, solar_w_m2=sol)) == pytest.approx("ABCDEF".index(cls))


def test_stability_continuous_across_bin_edges(base):
    for edge in (2.0, 3.0, 5.0, 6.0):
        lo = field.stability_index(replace(base, wind_ms=edge - 0.01))
        hi = field.stability_index(replace(base, wind_ms=edge + 0.01))
        assert abs(hi - lo) < 0.05
    dusk = [field.stability_index(replace(base, solar_w_m2=s, cloud_pct=20.0)) for s in np.linspace(0, 100, 21)]
    assert np.abs(np.diff(dusk)).max() < 0.2, "continuous night–day transition"


def test_density_never_raises_local_wind(model):
    prev = None
    for sc in np.arange(0.5, 2.01, 0.1):
        r = model.wind_ratio(float(round(sc, 2)))
        if prev is not None:
            assert ((r - prev) / prev).max() < 1e-3
        prev = r
