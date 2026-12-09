import numpy as np
import pandas as pd

from twin import params

N_BLOCKS = 183 * 6


def test_turnstile_identity_bounds_convergence(result):
    t = result["m3"]["turn"]
    bal, e, x = (t[c].to_numpy() for c in ("balance", "entries", "exits"))
    jump = np.flatnonzero(np.diff(t.index) != pd.Timedelta(hours=1))
    diff = np.diff(bal) - (e[1:] - x[1:])
    diff[jump] = 0
    assert (diff == 0).all()
    assert (bal >= 0).all() and bal.max() <= params.get("people.capacity")
    assert (t[t.index.hour == 4]["balance"] == 0).all()   # night base level (0)


def test_class_schedule_waves(result):
    t = result["m3"]["turn"]
    cal = result["m1"]["cal"]
    days = t.index.tz_localize(None).normalize()
    wk = t[(cal["day_type"].reindex(days) == "weekday_lecture").to_numpy()]
    ent = wk.groupby(wk.index.hour)["entries"].mean()
    assert ent.idxmax() in (7, 8)                     # wave before the 08:30 lecture
    assert ent[12] > ent[11]                          # second wave before 13:30
    ex = wk.groupby(wk.index.hour)["exits"].mean()
    assert ex.loc[17:19].mean() > ex.loc[9:11].mean()  # exit after 18:30


def test_late_june_population_drop(result):
    pop = result["m3"]["pop"]
    daily = pop["total_population"].resample("D").max()
    assert daily["2025-06-28":"2025-06-30"].mean() < 0.5 * daily["2025-06-10":"2025-06-20"].mean()
    dorm = pop["dorm_residents"].resample("D").max()
    assert dorm["2025-06-30"] < dorm["2025-06-02"] and dorm["2025-10-15"] > dorm["2025-06-30"]


def test_population_definition(result):
    pop = result["m3"]["pop"]
    assert (pop["total_population"] == pop["base_present"] + pop["turnstile_balance"]).all()
    assert (pop.select_dtypes("number") >= 0).all().all()
    assert pop["vadi_residents"].max() <= params.get("people.dorm")["vadi"]


def test_people_points_ranking(result):
    pp = result["m3"]["pp_h"]
    cal = result["m1"]["cal"]
    days = pp.index.tz_localize(None).normalize()
    wk = pp[(cal["day_type"].reindex(days) == "weekday_lecture").to_numpy()]
    day = wk[(wk.index.hour >= 9) & (wk.index.hour < 18)].groupby("point_id")["people_nearby"].mean()
    assert day.idxmax() == 5                                   # the library is the busiest
    assert day[2] > day[[1, 3, 7, 9]].max()                    # Arı Gate is busy
    assert day[3] > day[1] and day[9] < day[2]                 # 3 > 1; 9 is low
    eve = wk[(wk.index.hour >= 19) & (wk.index.hour < 23)].groupby("point_id")["people_nearby"].mean()
    assert eve[5] > eve[6] and eve[4] > eve[6]                 # in the evening the library and dormitory are full, the faculty empty
    assert eve[8] > day[8]                                      # evening walk at the pond


def test_blocks(tables):
    assert len(tables["turnstile_people"]) == N_BLOCKS
    assert len(tables["campus_population"]) == N_BLOCKS
    pp = tables["people_points"]
    assert len(pp) == N_BLOCKS * 9 and pp["people_nearby"].dtype.kind == "i"
