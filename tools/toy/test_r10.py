"""15.18: the derived horizons.  python -m pytest -q test_r10.py"""
import dataclasses
import math
import random

import pytest

import toy2

O, R = 0.073, 0.082
FORMS = tuple(toy2.R10_FORMS)


def y(form, x, a=0.3, t_e=3.0, T=2.0, delta=50.0):
    hz, bd = toy2.R10_FORMS[form]
    return toy2.r10_y(T, R, O, delta, x, a, t_e, hz, bd)


def w(form, x, a=0.3, t_e=3.0, T=2.0, delta=50.0):
    return toy2.wait_limit_w10(T, R, O, delta, x, 0.0, a, t_e, form)


def test_min_horizon_is_min_of_evidence_and_clearing_time():
    for he, a, x in ((3.0, 0.3, 0.5), (3.0, 1.5, 0.83), (0.2, 1.5, 0.83), (3.0, 0.3, 1.2)):
        tc = a * x / (1 - x) if x < 1 else math.inf
        h = he * a * x / max(a * x, he * max(1 - x, 0.0))
        assert math.isclose(h, min(he, tc), rel_tol=1e-12)


def test_every_form_is_inert_at_T_infinite():
    random.seed(3)
    for _ in range(20000):
        x = random.choice([0.0, 1.0, random.uniform(0, 3)])
        a, te, d = random.expovariate(1.0), random.expovariate(0.2), 10 ** random.uniform(-3, 3)
        for f in FORMS:
            assert toy2.wait_limit_w10(math.inf, R, O, d, x, 0.0, a, te, f) == math.inf


def test_no_term_without_evidence():
    for f in ("rev10min_c",):
        assert w(f, 0.83, t_e=R) == 2.0 - R
    for f in ("rev10min_a", "rev10sum_a"):            # the head term alone: delta ln(T/(a+o)) > 0 for a + o < T, so no shed
        assert w(f, 0.83, t_e=R) == 2.0 - R


def test_min_forms_are_continuous_at_x_1_with_an_absolute_bound():
    """Absolute: just below 1 the min horizon is the evidence age (t_c > he), so y moves only through xb above 1; |dy| <= eps * |y| + 1e-12."""
    for f in ("rev10min_c", "rev10min_a"):
        for eps in (1e-3, 1e-6, 1e-9):
            lo, mid, hi = y(f, 1 - eps), y(f, 1.0), y(f, 1 + eps)
            assert abs(lo - mid) <= 1e-12 * max(1.0, abs(mid))
            assert abs(hi - mid) <= eps * abs(mid) + 1e-12


def test_sum_form_diverges_logarithmically_below_1():
    """The summed bet is not continuous in the finite sense at x = 1: y(1 - eps) grows as delta he ln(1/eps) / (o + a)."""
    a, he, d = 0.3, 3.0 - R, 50.0
    g = y("rev10sum_a", 1 - 1e-6) - y("rev10sum_a", 1 - 1e-3)
    assert g == pytest.approx(d * he * math.log(1000) / (O + a), rel=0.01)
    assert y("rev10sum_a", 1.0) == math.inf


def test_cap_of_min_c_is_non_increasing_in_age():
    for x in (0.3, 0.83, 0.99, 1.0, 1.3):
        for d in (0.05, 0.5, 50.0):
            ws = [w("rev10min_c", x, a=a, delta=d) for a in (0.0, 0.01, 0.1, 0.3, 1.0, 1.5)]
            assert all(b <= a_ + 1e-15 for a_, b in zip(ws, ws[1:]))


def test_band_a_decision_is_not_monotone_in_age_where_the_evidence_age_binds():
    """Reported property (15.18.2): with H = he (t_c > he), he S(a) falls with a while the head term rises, so a younger head can pass where an older fails."""
    d, he = 0.5, 0.3
    zs = [y("rev10min_a", 0.95, a=a, t_e=he + R, delta=d) for a in (0.01, 0.05, 0.2, 0.6, 1.2)]
    assert any(b < a_ for a_, b in zip(zs, zs[1:]))


def test_delta_continuity_through_the_presets():
    for f in FORMS:
        for d in (0.005, 0.5, 50.0):
            ys = [y(f, 0.83, delta=d * k) for k in (0.98, 1.0, 1.02)]
            assert math.isclose(ys[1] - ys[0], ys[2] - ys[1], rel_tol=1e-9, abs_tol=1e-12)


def _trace(cfg):
    import hashlib
    sm = toy2.Sim(dataclasses.replace(cfg, want_trace=True))
    r = sm.run()
    h = hashlib.sha256()
    for e in r["_trace"]:
        h.update(repr(e).encode())
    return h.hexdigest()


@pytest.mark.parametrize("form", FORMS + ("rev9",))
def test_each_form_at_T_infinite_is_R7p_trace_for_trace(form):
    import confirm_r8 as R8
    key = ("lt", math.inf, 0.0)
    a = dataclasses.replace(R8.bjob("CL-long", key, "R7'", 1).builder(0), n_total=60000)
    b = dataclasses.replace(R8.bjob("CL-long", key, "R7'", 1, dict(wait_limit_form=form), form).builder(0), n_total=60000)
    assert _trace(a) == _trace(b)
