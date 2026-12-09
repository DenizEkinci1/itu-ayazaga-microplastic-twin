import numpy as np

from twin import params, pond, validate

N_ROWS = 183 * 6 * 9


def test_microplastics_table(tables):
    mp = tables["microplastics"]
    assert len(mp) == N_ROWS and not mp.duplicated(["block_start", "point_id"]).any()
    assert (mp["mp_true"] > 0).all() and mp["mp_true"].notna().all()
    assert {"mp_true", "mp_measured", "mp_true_ug_m3", "below_lod", "dry_dep_mp_m2", "wet_dep_mp_m2"} <= set(mp.columns)


def test_levels_in_selected_regime(tables):
    means = tables["microplastics"].groupby("point_id")["mp_true"].mean()
    assert means.between(1, 10).all()           # ≥10–20 µm regime: 1–10 MP/m³


def test_spatial_ranking(tables):
    means = tables["microplastics"].groupby("point_id")["mp_true"].mean()
    assert means.idxmax() == 2                  # Arı Gate (traffic 5x)
    assert means.idxmin() == 8                  # pond
    assert means[2] > means[5]                  # roadside > library


def test_effect_directions(result):
    coefs = validate.effect_regression(result["m4"]["mp_h"], result["m1"]["met_h"], result["m2"]["tr_h"])
    for col, sign in validate.EXPECTED_SIGNS.items():
        assert (np.sign(coefs[col]) == sign).all(), col


def test_rain_lag_counterfactual(result):
    eff = validate.rain_lag_effect(result["m4"]["mp_h"])
    assert (eff["rain_hour"] < eff["after_1_6h"]).all()
    assert (eff["after_1_6h"] < eff["after_7_12h"]).all()
    assert (eff["after_7_12h"] < 1).all()


def test_leaf_capture_seasonal(tables):
    mp = tables["microplastics"]
    leaf = mp.groupby([mp["block_start"].dt.month, "point_id"])["f_leaf"].mean().unstack()
    assert (leaf.loc[12] > leaf.loc[6]).all()   # less capture in leafless December


def test_wind_direction_downwind(result):
    h = result["m4"]["mp_h"]
    lib = h[h["point_id"] == 5]
    assert lib[lib["f_direction"] > 1]["src_traffic"].mean() > lib[lib["f_direction"] < 1]["src_traffic"].mean()


def test_wet_deposition_only_with_rain(tables):
    mp = tables["microplastics"]
    assert (mp.loc[mp["precipitation_mm"] == 0, "wet_dep_mp_m2"] == 0).all()
    assert (mp.loc[mp["precipitation_mm"] > 0, "wet_dep_mp_m2"] > 0).all()


def test_measurement_noise_and_lod(tables):
    mp = tables["microplastics"]
    assert (mp["mp_measured"].isna() == mp["below_lod"]).all()
    ok = mp[~mp["below_lod"]]
    assert not np.allclose(ok["mp_measured"], ok["mp_true"])           # there is noise
    # the blank-corrected count estimator is unbiased over all rows (without LOD selection)
    eff_vol = params.get("sensor.flow_m3_per_h") * params.get("meta.block_hours") * params.get("sensor.recovery")
    est = (mp["sensor_counts"] - params.get("sensor.blank_mean")) / eff_vol
    assert abs(est.mean() / mp["mp_true"].mean() - 1) < 0.05
    assert mp["sensor_counts"].dtype.kind == "i" and (mp["sensor_counts"] >= 0).all()


def test_pond_water_and_balance(result, tables):
    pw = tables["pond_water"]
    assert len(pw) == 183 * 6 and (pw["water_mp_per_l"] > 0).all()
    assert validate.pond_mass_balance(result["m4"]["pond_h"]) < 1e-3
    g = pond.geometry()
    assert abs(g["mean_depth_m"] - params.get("pond.capacity_m3") / params.get("pond.area_m2")) < 1e-9
    # after rain (with the runoff lag) the pond water concentration rises
    ph = result["m4"]["pond_h"]
    wet = ph["in_runoff"] > 0
    assert ph.loc[wet, "water_mp_per_l"].mean() > ph.loc[~wet, "water_mp_per_l"].mean()


def test_full_validation_passes(result, tables):
    _, ok = validate.report(tables, result)
    assert ok
