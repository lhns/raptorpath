"""Q34 (three-knobs-revision4.md 15.16): the per-unit reading of U.  python -m pytest -q test_q34.py"""
import math

import numpy as np

import q34_score as Q


def test_terms_keep_only_units_delivered_within_T():
    h = np.array([0.0, 0.1, 0.2, 0.3])
    dl = np.array([0.05, 0.6, -1.0, 2.6])          # delays 0.05, 0.5, undelivered, 2.3
    t = Q.terms(h, dl, T=2.0)
    assert t["n"] == 2
    assert math.isclose(t["sum_ln"], math.log(0.05) + math.log(0.5))
    assert math.isclose(t["sum_d"], 0.55)


def test_utility_is_log_share_minus_delta_mean_log_delay():
    t = dict(n=2, sum_ln=math.log(0.05) + math.log(0.5), sum_d=0.55)
    u = Q.utility(t, N=4, delta=50.0)
    assert math.isclose(u["thr"], math.log(0.5))
    assert math.isclose(u["delay"], 50.0 * (math.log(0.05) + math.log(0.5)) / 2)
    assert math.isclose(u["U"], u["thr"] - u["delay"])
    assert math.isclose(u["U_lnmean"], math.log(0.5) - 50.0 * math.log(0.275))


def test_a_unit_is_a_net_loss_exactly_beyond_dg_times_e_to_the_one_over_delta():
    rng = np.random.default_rng(0)
    d = rng.uniform(0.05, 0.2, 1000)
    N, delta = 1200, 50.0
    base = dict(n=len(d), sum_ln=float(np.log(d).sum()), sum_d=float(d.sum()))
    dg = math.exp(base["sum_ln"] / base["n"])
    edge = dg * math.exp(1.0 / delta)
    u0 = Q.utility(base, N, delta)["U"]
    for f, sign in ((0.98, +1), (1.02, -1)):
        x = edge * f
        t = dict(n=base["n"] + 1, sum_ln=base["sum_ln"] + math.log(x), sum_d=base["sum_d"] + x)
        assert sign * (Q.utility(t, N, delta)["U"] - u0) > 0


def test_utility_is_linear_in_delta_through_the_presets():
    t = dict(n=10, sum_ln=10 * math.log(0.1), sum_d=1.0)
    for p in (0.005, 0.5, 50.0):
        us = [Q.utility(t, 20, p * k)["U"] for k in (0.98, 1.0, 1.02)]
        assert math.isclose(us[1] - us[0], us[2] - us[1], rel_tol=1e-9)
