"""R9, one wait law across x = 1 (three-knobs-revision4.md 15.17.3).  python -m pytest -q test_r9.py"""
import dataclasses
import hashlib
import math

import pytest

import toy2

O, R = 0.073, 0.082


def w9(x, a=1.5, t_e=5.0, T=2.0, delta=50.0):
    return toy2.wait_limit_w9(T, R, O, delta, x, 0.0, a, t_e)


def test_horizon_is_the_evidenced_age_at_and_above_x_1_and_never_divides_by_1_minus_x():
    for x in (1.0, 1.0 + 1e-12, 1.2, 3.0):
        assert math.isclose(toy2.r9_horizon(4.0, 0.7, x), 4.0, rel_tol=1e-15)
    assert toy2.r9_horizon(4.0, 0.7, 1.0) == pytest.approx(4.0)


def test_horizon_is_zero_without_a_backlog_without_evidence_or_without_age():
    assert toy2.r9_horizon(4.0, 0.0, 0.8) == 0.0
    assert toy2.r9_horizon(4.0, 1.0, 0.0) == 0.0          # D_hat = inf reads x = 0
    assert toy2.r9_horizon(0.0, 1.0, 0.8) == 0.0
    assert toy2.r9_horizon(0.0, 0.0, 1.0) == 0.0          # 0 / floor, no 0/0


def test_horizon_saturates_at_the_clearing_time_below_x_1():
    he, a, x = 1e9, 1.5, 0.83
    assert math.isclose(toy2.r9_horizon(he, a, x), a * x / (1 - x), rel_tol=1e-6)


def test_cap_is_continuous_through_x_1_from_both_sides():
    for eps in (1e-3, 1e-6, 1e-9):
        lo, hi = w9(1 - eps), w9(1 + eps)
        assert abs(hi - lo) <= 10 * eps * max(lo, hi)


def test_cap_moves_by_at_most_its_elasticity_bound_through_plus_minus_2_percent_at_x_1():
    """Continuous, but steep in x just below 1: H's x-elasticity there is he/(he + t_c)/(1 - x) (about 3 at x = 0.98 with these inputs)."""
    w0 = w9(1.0)
    he, tc = 5.0 - R, 1.5 * 0.98 / 0.02
    bound = 0.02 * (1.0 + he / (he + tc) / 0.02) + 0.005
    for f in (0.98, 1.02):
        assert abs(w9(f) / w0 - 1) <= bound


def test_cap_is_continuous_in_delta_through_every_preset():
    for d in (0.005, 0.5, 50.0):
        for x in (0.5, 0.83, 1.0, 1.2):
            w = [w9(x, delta=d * k) for k in (0.98, 1.0, 1.02)]
            assert all(abs(v / w[1] - 1) <= 0.0205 for v in w)


def test_cap_is_non_increasing_in_the_heads_age_so_expiry_is_a_threshold():
    for x in (0.3, 0.83, 0.99, 1.0, 1.3):
        for d in (0.05, 0.5, 50.0):
            for T in (0.4, 2.0):
                ws = [w9(x, a=a, delta=d, T=T) for a in (0.0, 0.001, 0.01, 0.1, 0.3, 1.0, 1.5, 3.0)]
                assert all(b <= a_ + 1e-15 for a_, b in zip(ws, ws[1:]))


def test_inert_at_T_infinite_and_zero_at_T_below_R():
    for x in (0.0, 0.83, 1.0, 1.5):
        assert w9(x, T=math.inf) == math.inf
        assert w9(x, T=R / 2) == 0.0


def test_no_term_before_one_round_of_evidence():
    c = 2.0 - R
    for x in (0.83, 1.2):
        assert w9(x, t_e=R) == c / max(1.0, x)


def test_horizon_elasticity_in_x_is_bounded():
    he, a = 3.0, 1.5
    for x in (0.5, 0.83, 0.95):
        tc = a * x / (1 - x)
        h0, h1 = toy2.r9_horizon(he, a, x), toy2.r9_horizon(he, a, x * 1.001)
        el = (h1 / h0 - 1) / 0.001
        assert 0 <= el <= he / (he + tc) / (1 - x) * 1.01 + 1e-9


# ---- the build: inert at T = inf, trace for trace --------------------------------------------------------------------------------
def _trace(cfg):
    sm = toy2.Sim(dataclasses.replace(cfg, want_trace=True))
    r = sm.run()
    h = hashlib.sha256()
    for e in r["_trace"]:
        h.update(repr(e).encode())
    return h.hexdigest(), sm.intake_expired_deq


@pytest.mark.parametrize("cell,n", [("CL-long", 60000), ("OV-long", 30000)])
def test_r9_at_T_infinite_is_R7p_trace_for_trace(cell, n):
    import confirm_r8 as R8
    key = ("lt", math.inf, 0.0)
    a = R8.bjob(cell, key, "R7'", 1).builder(0)
    b = R8.bjob(cell, key, "R7'", 1, dict(wait_limit_form="rev9"), "R9").builder(0)
    a, b = (dataclasses.replace(c, n_total=n) for c in (a, b))
    ta, tb = _trace(a), _trace(b)
    assert ta == tb
