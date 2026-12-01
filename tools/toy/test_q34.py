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


# ---- 15.16.7: U_N, every unit handed over, a unit not delivered by T charged delay T ------------------------------------------------
import q34n_score as QN  # noqa: E402


def _u(d, N, T, delta):
    d = np.asarray(d, float)
    h = np.zeros(len(d))
    dl = np.where(np.isfinite(d), d, -1.0)
    return QN.u_n(h, dl, N, T, delta)["U"]


def test_un_charges_lost_and_never_sent_units_ln_T():
    u = QN.u_n(np.zeros(3), np.array([0.1, -1.0, 3.0]), 4, 2.0, 1.0)
    assert u["n_T"] == 1
    assert math.isclose(u["delay"], (math.log(0.1) + 3 * math.log(2.0)) / 4)
    assert math.isclose(u["thr"], math.log(1 / 4))


def test_un_delay_term_is_continuous_at_T_and_the_throughput_term_steps_by_one_unit():
    base = [0.01] * 9
    lo, hi = _u(base + [2.0 - 1e-12], 10, 2.0, 50.0), _u(base + [2.0 + 1e-12], 10, 2.0, 50.0)
    assert math.isclose(lo - hi, math.log(10 / 10) - math.log(9 / 10), rel_tol=1e-6)


def test_un_is_non_increasing_in_a_units_delay():
    base = [0.01] * 9
    us = [_u(base + [x], 10, 2.0, 50.0) for x in (0.005, 0.01, 0.1, 1.0, 1.999, 2.0, 2.5, math.inf)]
    assert all(b <= a + 1e-12 for a, b in zip(us, us[1:]))


def test_dropping_a_delivered_unit_never_raises_un():
    rng = np.random.default_rng(1)
    d = rng.uniform(0.005, 1.9, 200)
    for delta in (0.005, 0.5, 50.0):
        u0 = _u(d, 220, 2.0, delta)
        for k in range(0, 200, 17):
            dd = d.copy(); dd[k] = math.inf
            assert _u(dd, 220, 2.0, delta) < u0


def test_un_at_T_infinite_scores_any_lost_unit_minus_infinity():
    assert _u([0.01, 0.02], 2, math.inf, 0.5) > -math.inf
    assert _u([0.01, math.inf], 2, math.inf, 0.5) == -math.inf


def test_un_counts_only_delivered_units_in_throughput_at_T_infinite():
    u = QN.u_n(np.zeros(2), np.array([0.1, -1.0]), 2, math.inf, 0.5)
    assert u["n_T"] == 1
