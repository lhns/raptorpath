#!/usr/bin/env python3
"""Session rejoin-5's BLOCKING replay (the rejoin-handshake rtt0 change, docs/derivations/leg-rejoin-owner-loop.md 3.9): the rejoin-5 scorer on the twelve real O1v rows of session rejoin-4 (binary 648c900d = rejoin-fix2,
main's rejoin), scrubbed to the lines the scorer reads (fixtures/rejoin/rj4_o1v_M_*). They ran under another draw, so each row's onset and duration are read from its own [BLACKOUT] start stamp. They are scored as rejoin-5 B
(BASE) rows: the ladder BASE predicts (r0 = 0.333 s: one rung at 0.999 s) must read e_base within the E_BAND on the rows it covers. The same rows scored as M rows read witness UNKNOWN (no CAND gauges). One row (s817) is then
given the CAND gauges to wire the witness, hs_tx and `[RJ]` parse; the HSPRED branches run on constructed rows; the draw, budget and session shape are pinned."""
import hermetic  # noqa: F401
import gzip
import io
import json
import os
import random
import re
import statistics
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin as s  # noqa: E402
import netem_ge  # noqa: E402

FXD = os.path.join(HERE, "fixtures", "rejoin")
fails = 0


def check(name, ok, detail=""):
    global fails
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"  [{detail}]"))
    if not ok:
        fails += 1


def fx(n):
    p = os.path.join(FXD, n)
    return gzip.open(p, "rt", encoding="utf-8").read() if n.endswith(".gz") else open(p, encoding="utf-8").read()


# seed: (rep, ph, ret_c, e_base) as recorded by the coordinator's replay of the stored rows
RJ4 = {"997": (1, 1.115, 0.922, 0.037), "214": (2, 0.754, 0.344, 0.098), "950": (3, 0.497, 0.184, -0.319), "415": (4, 1.460, 0.591, 0.051), "476": (5, 0.826, 0.247, 0.073), "234": (6, 1.985, 0.044, 0.029),
       "193": (7, 1.168, 0.866, 0.034), "817": (8, 0.075, 0.971, 0.046), "581": (9, 1.198, 0.923, 0.121), "215": (10, 0.203, 1.840, 1.043), "774": (11, 1.538, 1.516, 1.054), "197": (12, 0.199, 0.831, 0.030)}
N_OBS = {"215": 1, "774": 1}
WINDOW = ("950", "817", "215", "197")


def row(seed, rep, arm, blk=None, cli=None, srv=None, prefix="rj4"):
    """A stored row scored as the arm's row. The stored rows predate the neighbour pin, so the pin's witness is not read (neigh=False); the witness itself is tested on the stub rows below."""
    n = f"{prefix}_o1v_M_s{seed}_r{rep}"
    blk = blk if blk is not None else fx(n + "-blk.txt")
    m = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk)
    jit = pr.jitter
    pr.jitter = lambda stage, a, r: (float(m.group(1)), float(m.group(2)))
    try:
        return s.analyse("o1v", arm, seed, str(rep), 0, fx(n + "-drv.out"), cli if cli is not None else fx(n + "-c.log.gz"), srv if srv is not None else fx(n + "-s.log.gz"), blk, neigh=False)[0]
    finally:
        pr.jitter = jit


def score_rows(rows):
    with tempfile.NamedTemporaryFile("w", suffix=".log", delete=False, encoding="utf-8") as fh:
        for r in rows:
            fh.write("RJROW " + json.dumps(r, sort_keys=True) + "\n")
        fh.write("LD-BATTERY-DONE\n")
    buf = io.StringIO()
    try:
        s.score("rjO1v", fh.name, buf)
    finally:
        os.unlink(fh.name)
    return buf.getvalue()


# ── 0. the session: design, draw, budget; rejoin-3 and rejoin-4 are unchanged ──
pr.activate("rejoin-5")
check("rejoin-5 is active: seats B M, O1v alone, arms M B, M scored, n 12 + 12, minimum 10, owner lines and the handshake readings on, seeds 202612085 / 8085, no seam",
      pr.SESSION_NAME == "rejoin-5" and pr.SEAT_ORDER == ("B", "M") and pr.SESSION["rejoin-5"] == ("o1v",) and pr.STAGE_ARMS["o1v"] == ("M", "B") and pr.SCORED_ARMS["o1v"] == ("M",) and len(pr.table("o1v")) == 24
      and all(sorted(a for a in order) == ["B", "M"] for _, _, order in pr.draw("o1v")) and pr.MIN_VALID_O1V == 10 and pr.OWNER_LINES and pr.HS_SESSION and not pr.BASE_DIES
      and pr.DRAW_SEED == 202612085 and pr.ORDER_SEED == 8085 and pr.seams() == [], pr.seams())
dr = pr.draw("o1v")
prior = set()
for sess in ("rejoin-3", "rejoin-4"):
    pr.activate(sess)
    prior |= {int(sd) for _, sd, _ in pr.draw("o1v")}
pr.activate("rejoin-5")
perm = random.Random("202612085/o1v").sample(range(100, 1000), 900)
clean = [x for x in perm if x not in prior and netem_ge.drops(x, 20) == []]
early = [x for x in perm if x not in prior and netem_ge.drops(x, 20) != []]
check("the 18 seeds of rejoin-3's and rejoin-4's O1v draws are computed (6 + 12) and excluded", len(prior) == 18 and not (prior & {int(sd) for _, sd, _ in dr}) and pr.prior_o1v_seeds() == prior, len(prior))
check("draw: groups 0-7 are the first 8 clean seeds of the permutation (no drop among skbs 1-20), groups 8-11 the first 4 early ones (a drop among them)",
      [int(sd) for _, sd, _ in dr] == clean[:8] + early[:4] and all(netem_ge.drops(int(sd), 20) == [] for g_, sd, _ in dr[:8]) and all(netem_ge.drops(int(sd), 20) != [] for g_, sd, _ in dr[8:]), [sd for _, sd, _ in dr])
on = [pr.jitter("o1v", a, g + 1) for g in range(12) for a in ("M", "B")]
check("onsets: 21.00-21.30 on groups 0-7, 20.00-22.00 on groups 8-11, rounded to 0.01 s, equal for both arms of a group; D = 27 s on every row",
      all(pr.jitter("o1v", "M", g + 1) == pr.jitter("o1v", "B", g + 1) for g in range(12)) and all(21.0 <= pr.jitter("o1v", "M", g + 1)[0] <= 21.30 for g in range(8)) and all(20.0 <= pr.jitter("o1v", "M", g + 1)[0] <= 22.0 for g in range(8, 12))
      and all(round(o, 2) == o for o, _ in on) and all(d == 27.0 for _, d in on)
      and pr.jitter("o1v", "M", 3)[0] == round(21.0 + 0.30 * random.Random("rejoin5-onset:202612085:o1v:3").random(), 2), on[:4])
t5 = pr.draw_text("o1v")
check("the draw text adds class, netem_after_restore[60], ph_pred, W_cand12 and W_base per group", all(f" class={'clean' if g < 8 else 'early'} netem_after_restore[60]=" in ln and " ph_pred=" in ln and " W_cand12=" in ln and " W_base=" in ln for g, ln in enumerate(t5.splitlines())) and len(t5.splitlines()) == 12, t5[:300])
g0 = t5.splitlines()[0]
ph0 = pr.hs_ph_pred(pr.jitter("o1v", "M", 1)[0])
check("ph_pred = (onset - 18.89) mod 2 to 3 decimals, W_cand12 / W_base the ladders' waits at it", f"ph_pred={ph0:.3f} W_cand12={pr.hs_wait(ph0, 0.012):.3f} W_base={pr.hs_wait(ph0, 0.333):.3f}" in g0, g0)
check("the draw sha is registered", pr.draw_sha("o1v") == "a37280f5af8fc8d43ffd01cee5c2e8598943a58479d97b689695fd7d5fd1f832", pr.draw_sha("o1v"))
check("the ladder: L(0.333) = [0.999]; L(0.012) = 36, 108, 252, 540, 1116 ms; W(ph, r0) is the wait to the first rung at or after ph, else to T_a",
      [round(x, 6) for x in pr.hs_ladder(0.333)] == [0.999] and [round(x, 6) for x in pr.hs_ladder(0.012)] == [0.036, 0.108, 0.252, 0.54, 1.116] and abs(pr.hs_wait(0.5, 0.333) - 0.499) < 1e-9 and abs(pr.hs_wait(1.5, 0.333) - 0.5) < 1e-9
      and abs(pr.hs_wait(0.2, 0.012) - 0.052) < 1e-9 and abs(pr.hs_wait(1.2, 0.012) - 0.8) < 1e-9)
check("rejoin-5 budget: B rows priced like M rows (no BASE-DEATH timeout): worst 4076 s = 260 + 24 x 134 + 600, rehearsal 4588 s (tools tests priced at 4000 s, rejoin-4 keeps 3300); hard offsets 5400 s and 6000 s (the rehearsal) = the rule; O1v reachable",
      pr.worst_s("rejoin-5") == pr.typical_s("rejoin-5") == 260 + 24 * 134 + 600 == 4076 and pr.rehearsal_s("rejoin-5") == 4588 == 260 + 4000 + 60 + 268 and pr.TOOLS_TESTS_S == 4000 and pr.HARD_OFFSET_S["rejoin-5"] == pr.offset_rule_s(4076) == 5400
      and pr.HARD_OFFSET_S["rejoin-5-rehearsal"] == pr.offset_rule_s(4588) == 6000 and pr.reachable("rejoin-5") == [("o1v", 5140, 3816)] and pr.budget("rejoin-5") == 4076, (pr.worst_s("rejoin-5"), pr.rehearsal_s("rejoin-5")))
check("seat strings: M needs the candidate's gauge and log line, B (main, which rejoins) needs the `[RJ]` readout and forbids them", ("need", "hs_rtt0:") in pr.strings("M") and ("forbid", "hs_rtt0:") in pr.strings("B") and ("need", "unread_dropped") in pr.strings("B")
      and ("forbid", "rejoin QUIC handshake") in pr.strings("B"))
check("seat strings table, rejoin-5: B needs the pacer, the `[RJ]` readout and T-send and forbids the handshake strings; M needs all of them (both seats are main-based)",
      all(("need", x) in pr.strings("B") for x in pr.NEED_COMMON + pr.RJ_STRINGS + (pr.TSEND_STRING,)) and all(("forbid", x) in pr.strings("B") for x in pr.HS_STRINGS)
      and all(("need", x) in pr.strings("M") for x in pr.NEED_COMMON + pr.RJ_STRINGS + (pr.TSEND_STRING,) + pr.HS_STRINGS) and not any(k == "forbid" for k, _ in pr.strings("M")), (pr.strings("B"), pr.strings("M")))
pr.activate("rejoin-4")
check("rejoin-4 is byte-identical in behaviour: draw sha 18936cce, B rows still priced at the timeout (worst 3758 s), the tools tests still 3300 s, no handshake readings, no neighbour pin, no hs strings", pr.draw_sha("o1v").startswith("18936cce") and pr.worst_s("rejoin-4") == 3758 and pr.TOOLS_TESTS_S == 3300 and not pr.HS_SESSION and pr.BASE_DIES
      and ("forbid", "hs_rtt0:") not in pr.strings("M") and ("forbid", "unread_dropped") in pr.strings("B"))
pr.activate("rejoin-3")
check("rejoin-3 is byte-identical in behaviour: O1v draw sha a1906380", pr.draw_sha("o1v").startswith("a1906380") and not pr.OWNER_LINES and not pr.HS_SESSION)
pr.activate("rejoin-5")

# ── 1. the real rows as B (BASE) rows ──
brows = {sd: row(sd, rp, "B") for sd, (rp, *_rest) in RJ4.items()}
for sd, (rp, ph, ret_c, e_base) in RJ4.items():
    r = brows[sd]
    h = r.get("hsr") or {}
    ok = (r["status"] == "VALID" and r["verdict"] == "REPORT" and r["fails"] == [] and r["unknown"] == [] and set(r["clauses"]) == set(s.OWNER_HARD) and all(c["ok"] for c in r["clauses"].values())
          and h and abs(h["ph"] - ph) <= 0.002 and abs(h["ret_c"] - ret_c) <= 0.002 and abs(h["e_base"] - e_base) <= 0.003 and h["r0"] is None and h["W_cand"] is None and h["e_cand"] is None and h["witness"] is None
          and h["n_obs"] == N_OBS.get(sd, 0))
    check(f"rj4 s{sd} as a B row: VALID, every owner line passes as in rejoin-4, ph {h.get('ph')} ret_c {h.get('ret_c')} e_base {h.get('e_base')} (want {ph} / {ret_c} / {e_base}), n_obs {h.get('n_obs')}", ok, (r["status"], r["void_why"], r["fails"], h))
check("9 of the 12 rows have e_base inside E_BAND (-0.05, 0.15); s950 is off-model (the BASE ladder has no point there), s215 and s774 lost one round", sum(1 for r in brows.values() if s.E_BAND[0] <= r["hsr"]["e_base"] <= s.E_BAND[1]) == 9
      and [sd for sd, r in brows.items() if not s.E_BAND[0] <= r["hsr"]["e_base"] <= s.E_BAND[1]] == ["950", "215", "774"])
check("thresholds are named constants: WINDOW_PH (0.05, 0.50), E_BAND (-0.05, 0.15), SEP_MIN 0.25, MIN_WINDOW 6", s.WINDOW_PH == (0.05, 0.50) and s.E_BAND == (-0.05, 0.15) and s.SEP_MIN == 0.25 and s.MIN_WINDOW == 6 and not hasattr(s, "E_BASE_MAX"))
t = score_rows(list(brows.values()))
w_in = [sd for sd, r in brows.items() if s.WINDOW_PH[0] <= r["hsr"]["ph"] <= s.WINDOW_PH[1]]
check("HSBASE over the B window rows (ph in [0.05, 0.50]: s950, s817, s215, s197): window=4, m_base = median(-0.319, 0.046, 1.043, 0.030) = 0.038 (0.039 from the scorer's own e_base values: -0.318, 0.047, 1.044, 0.031)", sorted(w_in) == sorted(WINDOW) and re.search(r"HSBASE stage=o1v window=4 m_base=(\S+) ", t) and abs(float(re.search(r"HSBASE stage=o1v window=4 m_base=(\S+) ", t).group(1)) - 0.038) <= 0.002, [x for x in t.splitlines() if x.startswith("HSBASE")])
check("the B rows print HSROW lines (both arms), none with CAND gauges; the stage label is over M only (no M rows: NOT SHOWN)", sum(1 for x in t.splitlines() if x.startswith("HSROW stage=o1v arm=B ")) == 12 and "hs_rtt0=" not in "".join(x for x in t.splitlines() if x.startswith("HSROW"))
      and "REJOINSTAGE stage=o1v arm=M NOT SHOWN" in t and "REJOINSTAGE stage=o1v arm=B" not in t, [x for x in t.splitlines() if x.startswith(("REJOINSTAGE", "HSPRED"))])
check("an HSROW line carries ph, r0, W_cand, W_base, ret_c, e_cand, e_base, n_obs, class and burst", any(x.startswith("HSROW stage=o1v arm=B s215 r10 ph=0.203 ph_real=-(grid) r0=- W_cand=- W_base=0.796 ret_c=1.84 e_cand=- e_base=1.044 n_obs=1 class=") and " burst=" in x for x in t.splitlines()), [x for x in t.splitlines() if "s215" in x and x.startswith("HSROW")])

# ── 1b. registration 3's replay: the six rejoin-3 M fixtures (rj3_o1v_M_*, same binary 648c900d, same cell, D = 27 s) beside rejoin-4's twelve, all 18 scored as B rows ──
# seed: (rep, ph, ret_c, e_base, swapped, inc_at_ret): `swapped` = the attempt that swapped was pending at the restore (the grid phase on a B row), `inc_at_ret` = the server's incomings at the client's return
RJ3 = {"534": (2, 1.756, 3.203, 2.959, "next", None), "662": (3, 0.071, 0.827, -0.101, "pending", 2), "694": (6, 0.756, 1.292, 1.049, "next", None), "744": (4, 1.346, 1.705, 1.051, "next", None),
       "790": (5, 0.456, 1.591, 1.048, "next", None), "859": (1, 0.157, 0.753, -0.089, "pending", 0)}
RJ4X = {"997": ("next", None), "214": ("pending", 2), "950": ("pending", 2), "415": ("next", None), "476": ("pending", 2), "234": ("next", None), "193": ("next", None), "817": ("pending", 1), "581": ("next", None),
        "215": ("next", None), "774": ("next", None), "197": ("pending", 1)}
b3 = {sd: row(sd, rp, "B", prefix="rj3") for sd, (rp, *_r) in RJ3.items()}
ok3 = all(b3[sd]["status"] == "VALID" and abs(b3[sd]["hsr"]["ph"] - ph) <= 0.002 and abs(b3[sd]["hsr"]["ret_c"] - rc) <= 0.002 and abs(b3[sd]["hsr"]["e_base"] - eb) <= 0.003 and b3[sd]["hsr"]["swapped"] == sw_ and b3[sd]["hsr"]["inc_at_ret"] == inc
          for sd, (rp, ph, rc, eb, sw_, inc) in RJ3.items())
check("the six rejoin-3 M fixtures replay as B rows: VALID, ph / ret_c / e_base / swapped / inc_at_ret as pinned (s662 e_base -0.101, s859 -0.089)", ok3, {sd: (r["status"], r["hsr"]["ph"], r["hsr"]["ret_c"], r["hsr"]["e_base"], r["hsr"]["swapped"], r["hsr"]["inc_at_ret"]) for sd, r in b3.items()})
check("every rejoin-4 row reads the pinned `swapped`", all(brows[sd]["hsr"]["swapped"] == sw_ for sd, (sw_, _) in RJ4X.items()), {sd: brows[sd]["hsr"]["swapped"] for sd in RJ4X})
inc = {**{f"rj4 s{sd}": brows[sd]["hsr"]["inc_at_ret"] for sd in RJ4X}, **{f"rj3 s{sd}": b3[sd]["hsr"]["inc_at_ret"] for sd in RJ3}}
check("inc_at_ret (the server's incomings at the client's return, rows whose swapping attempt was pending): 2 on rj4 s950, s214, s476 and rj3 s662 (a blackout-era packet arrived), 1 on rj4 s817 and s197; rj3 s859 reads 0 (its server's [RJ] line at the return precedes the Incoming's count: the line at 50.0 s reads 1); None on every `next` row",
      [inc[k] for k in ("rj4 s950", "rj4 s214", "rj4 s476", "rj3 s662")] == [2, 2, 2, 2] and [inc[k] for k in ("rj4 s817", "rj4 s197")] == [1, 1] and inc["rj3 s859"] == 0
      and all(v is None for k, v in inc.items() if k not in ("rj4 s950", "rj4 s214", "rj4 s476", "rj3 s662", "rj4 s817", "rj4 s197", "rj3 s859")), inc)
allb = {**{f"rj4 s{sd}": r for sd, r in brows.items()}, **{f"rj3 s{sd}": r for sd, r in b3.items()}}
inb = lambda e: s.E_BAND[0] <= e <= s.E_BAND[1]  # noqa: E731
win18 = {k: r for k, r in allb.items() if s.WINDOW_PH[0] <= r["hsr"]["ph"] <= s.WINDOW_PH[1]}
print("replay (18 stored rows as B rows): row ph ret_c e_base swapped inc_at_ret")
for k, r in sorted(allb.items()):
    h_ = r["hsr"]
    print(f"   {k:9s} ph={h_['ph']:<6} ret_c={h_['ret_c']:<6} e_base={h_['e_base']:<7} {'window' if k in win18 else '      '} {'in-band ' if inb(h_['e_base']) else 'off-band'} swapped={h_['swapped']:<8} inc_at_ret={h_['inc_at_ret']}")
check("the replay's counts over the 18 stored rows: 18 VALID, 9 inside E_BAND; the HSPRED window (ph 0.05-0.50) holds 7 rows (rj4 s950 s817 s215 s197, rj3 s662 s790 s859), 2 of them inside the band (s817, s197): the window median e_base 0.031 is inside it only because the misses fall on both sides",
      len(allb) == 18 and all(r["status"] == "VALID" for r in allb.values()) and sum(inb(r["hsr"]["e_base"]) for r in allb.values()) == 9 and sorted(win18) == sorted(["rj4 s950", "rj4 s817", "rj4 s215", "rj4 s197", "rj3 s662", "rj3 s790", "rj3 s859"])
      and sorted(k for k, r in win18.items() if inb(r["hsr"]["e_base"])) == ["rj4 s197", "rj4 s817"] and round(statistics.median(r["hsr"]["e_base"] for r in win18.values()), 3) == 0.031 and sum(1 for r in allb.values() if r["hsr"]["swapped"] == "pending") == 7,
      sorted(win18))
t18 = score_rows(list(allb.values()))
check("the scorer's own lines over the 18 rows: HSBASE window=7, HSINC arm=B valid=18 swapped_pending=7 swapped_next=11 inc_ge2=4, the HSROW line prints swapped and inc_at_ret",
      "HSBASE stage=o1v window=7 " in t18 and "HSINC stage=o1v arm=B valid=18 swapped_pending=7 swapped_next=11 inc_ge2=4" in t18 and any(x.startswith("HSROW stage=o1v arm=B s950 ") and x.endswith("swapped=pending inc_at_ret=2") for x in t18.splitlines()),
      [x for x in t18.splitlines() if x.startswith(("HSBASE", "HSINC"))])

# ── 2. negative control: the same rows as M rows have no CAND gauges ──
mrows = {sd: row(sd, rp, "M") for sd, (rp, *_rest) in RJ4.items()}
check("the same twelve rows scored as M rows (a BASE binary under the candidate's name): witness FAIL on every row (hs_rtt0 absent at an end that started an attempt), hs_tx UNKNOWN, r0 / W_cand / e_cand unread", all(r["hsr"]["witness"] == "FAIL" and "hs_rtt0 absent" in r["hsr"]["detail"]["witness"] and r["hsr"]["hs_tx"] == "UNKNOWN" and r["hsr"]["r0"] is None and r["hsr"]["e_cand"] is None for r in mrows.values()), [(sd, r["hsr"]["witness"], r["hsr"]["detail"]["witness"]) for sd, r in mrows.items() if r["hsr"]["witness"] != "FAIL"])
t = score_rows(list(mrows.values()))
check("... and HSPRED reads REFUTED (never HOLDS), naming the absent gauge", "HSPRED stage=o1v REFUTED window=0 " in t and "hs_rtt0 absent" in t, [x for x in t.splitlines() if x.startswith("HSPRED")])
check("... and REJOINSTAGE arm=M is the owner lines' label alone: it HOLDS on these rows as in rejoin-4 (median 0.849 s)", "REJOINSTAGE stage=o1v arm=M HOLDS" in t and "median=0.849" in t, [x for x in t.splitlines() if x.startswith(("REJOINSTAGE", "RETURN-MEDIAN"))])

# ── 3. gauge wiring on one real row (s817): the CAND tokens and log lines appended ──
ESC = "\x1b"


def info_line(wall_s, server, hs_us, rtt0_us):
    """The engine's `rejoin QUIC handshake` line as the tracing subscriber prints it (io_owner.rs established(): message first, then the fields)."""
    ts = lambda: wall_s  # noqa: E731
    f = lambda k, v: f"{ESC}[3m{k}{ESC}[0m{ESC}[2m={ESC}[0m{v}"  # noqa: E731
    return f"{ESC}[2m{ts()}{ESC}[0m {ESC}[32m INFO{ESC}[0m {ESC}[2mraptorpath::transport::io_owner{ESC}[0m{ESC}[2m:{ESC}[0m rejoin QUIC handshake {f('path', 0)} {f('server', 'true' if server else 'false')} {f('hs_us', hs_us)} {f('rtt0_us', rtt0_us)}"


def cand(text, gauges, info):
    """`text` with `gauges` appended to every [RJ] leg-0 token and, if `info`, one handshake INFO line before the end's `path recovered` line."""
    out, put = [], False
    for ln in text.splitlines():
        if ln.startswith("[RJ] t=") and " leg0=" in ln:
            ln = re.sub(r"( refused=)", gauges + r"\1", ln, count=1)
        if info and not put and "path recovered" in ln:
            out.append(info)
            put = True
        out.append(ln)
    if info and not put:
        out.append(info)
    return "\n".join(out) + "\n"


def gauges(rtt0=12000, hs_us=60000, hs_max=60000, lo=0, hi=0, cold=0, tx=0):
    return f",hs_rtt0:{rtt0},hs_us:{hs_us},hs_max_us:{hs_max},rtt0_lo:{lo},rtt0_hi:{hi},rtt0_cold:{cold},hs_tx:{tx}"


C17, S17 = fx("rj4_o1v_M_s817_r8-c.log.gz"), fx("rj4_o1v_M_s817_r8-s.log.gz")
BLK17 = s.parse_blk(fx("rj4_o1v_M_s817_r8-blk.txt"))
T_E17 = BLK17["off"][0]["after"]      # the injector's restore wall


def ts_for(ph_real, hs_us=60000, end_off=0.0):
    """The log timestamp of a handshake line whose attempt started ph_real before the restore and took hs_us (the line is stamped at the handshake's end)."""
    import datetime
    return datetime.datetime.fromtimestamp(T_E17 - ph_real + hs_us / 1e6 + end_off, tz=datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


TS_C, TS_S = ts_for(0.075), ts_for(0.075, end_off=0.001)      # the swapping attempt's real start on the grid (ph 0.075)
LAW = 9 * 12 * 1350 + 6000      # attempts 9, d(12 ms) = 2 + 2 x 5 rungs below 2 s = 12


def unk_end():
    """_hs_row on constructed ends where the server printed no [RJ] line at all: nothing to read."""
    cl_ = {"gen": 1, "attempts": 9, "abandoned": 8, "hs_rtt0": 12000, "hs_us": 60000, "hs_tx": 120000, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0}
    r_ = {"seat": "M", "phase": 0.26, "ret": {"c": 0.12}}
    s._hs_row(r_, {"c": {"rj": [{"legs": {0: cl_}}]}, "s": {"rj": []}}, info_line(TS_C, False, 60000, 12000), "", 0, None, T_E17)
    return r_["hsr"]


def m817(rtt0=12000, cold=0, hi=0, tx_c=120000, info_c=True, info_s=True, lo=0):
    return row("817", 8, "M", cli=cand(C17, gauges(rtt0=rtt0, cold=cold, hi=hi, tx=tx_c, lo=lo), info_line(TS_C, False, 60000, rtt0) if info_c else None),
               srv=cand(S17, gauges(rtt0=rtt0, cold=cold, hi=hi, tx=0, lo=lo), info_line(TS_S, True, 60000, rtt0) if info_s else None))


r = m817()
h = r["hsr"]
check("s817 with CAND gauges at both ends (hs_rtt0 12000, rtt0_lo/hi/cold 0, hs_tx 120000 within the law, one handshake line per end): witness ok, hs_tx ok, r0 0.012",
      r["status"] == "VALID" and h["witness"] == "ok" and h["hs_tx"] == "ok" and h["r0"] == 0.012 and h["info"] == {"c": 1, "s": 1}, (r["status"], h))
check("... W_cand = 0.033 (the first rung of the 12 ms ladder at or after ph 0.075 is 0.108), e_cand = ret_c - W_cand, e_base unchanged; the gauges print per end; sw_lag and the rtt0_lo bind fraction (0 / (9 attempts, 1 incoming)) are read",
      abs(h["W_cand"] - round(pr.hs_wait(0.075, 0.012), 3)) < 1e-9 and abs(h["e_cand"] - round(0.971 - pr.hs_wait(h["ph"], 0.012), 3)) <= 0.0015 and h["gauges"]["c"]["hs_rtt0"] == 12000 and h["gauges"]["s"]["hs_tx"] == 0
      and h["sw_lag"] is not None and h["lo_bind"] == {"c": 0.0, "s": 0.0}, h)
check("a CAND row's d(r0): 12 datagrams at 12 ms (rungs 36, 108, 252, 540, 1116 ms), 4 at 333 ms (rung 999 ms)", s.hs_dgrams(12000) == 12 == 2 + 2 * 5 and s.hs_dgrams(333000) == 4 and s.hs_dgrams(1000) == 2 + 2 * 9, (s.hs_dgrams(12000), s.hs_dgrams(333000), s.hs_dgrams(1000)))
bad = {"rtt0_cold 1": m817(cold=1), "no handshake line at the client": m817(info_c=False), "no handshake line at the server": m817(info_s=False), "hs_rtt0 800 us (below the 1 ms clamp)": m817(rtt0=800),
       "hs_rtt0 0 at the client (the gauge dead where an attempt started)": m817(rtt0=0)}
for why, rr in bad.items():
    check(f"witness FAIL: {why}", rr["hsr"]["witness"] == "FAIL", rr["hsr"]["detail"])
check("a ceiling bind is NOT a witness FAIL: hs_rtt0 333000 (the clamp's ceiling) and rtt0_hi 1 both read witness ok, name the ends in `ceiling`, and print the bind fraction per end (rtt0_hi / attempts 1/9 at the client, rtt0_hi / cands 1/1 at the server)",
      all(rr["hsr"]["witness"] == "ok" and rr["hsr"]["ceiling"] == ["c", "s"] for rr in (m817(rtt0=333000, tx_c=30000), m817(hi=1))) and m817(hi=1)["hsr"]["bind"] == {"c": round(1 / 9, 3), "s": 1.0}
      and m817()["hsr"]["ceiling"] == [] and m817()["hsr"]["bind"] == {"c": 0.0, "s": 0.0}, (m817(rtt0=333000, tx_c=30000)["hsr"], m817(hi=1)["hsr"]["bind"]))
over = m817(tx_c=LAW + 1)
under = m817(tx_c=LAW)
check(f"hs_tx above attempts x d x 1350 + 6000 = {LAW} FAILS; at the law it passes", over["hsr"]["hs_tx"] == "FAIL" and under["hsr"]["hs_tx"] == "ok" and over["hsr"]["witness"] == "ok", (over["hsr"]["detail"], under["hsr"]["detail"]))
FLOOR = 8 * (12 - 2) * 1200      # abandoned 8 x (d(12 ms) - 2) x 1200: the ladder of the dead attempts, one rung of tolerance
check(f"the LOWER side of hs_tx is scored: below abandoned x (d - 2) x 1200 = {FLOOR} FAILS, at it passes, and hs_tx 0 with abandoned attempts FAILS (a dead HsTxSocket gauge cannot pass)",
      m817(tx_c=FLOOR - 1)["hsr"]["hs_tx"] == "FAIL" and m817(tx_c=FLOOR)["hsr"]["hs_tx"] == "ok" and m817(tx_c=0)["hsr"]["hs_tx"] == "FAIL" and "below abandoned" in m817(tx_c=0)["hsr"]["detail"]["hs_tx"] and "hs_tx 0 with 8 abandoned" in m817(tx_c=0)["hsr"]["detail"]["hs_tx"],
      (m817(tx_c=FLOOR - 1)["hsr"]["detail"], m817(tx_c=0)["hsr"]["detail"]))
nogauge = row("817", 8, "M", cli=cand(C17, "", info_line(TS_C, False, 60000, 12000)), srv=cand(S17, "", info_line(TS_S, True, 60000, 12000)))
check("a leg-0 token without hs_rtt0 where an attempt / a candidate started reads witness FAIL (the gauge is absent), hs_tx UNKNOWN; an end with no [RJ] line at all reads UNKNOWN", nogauge["hsr"]["witness"] == "FAIL" and "hs_rtt0 absent" in nogauge["hsr"]["detail"]["witness"] and nogauge["hsr"]["hs_tx"] == "UNKNOWN"
      and unk_end()["witness"] == "UNKNOWN")
oneend = row("817", 8, "M", cli=cand(C17, gauges(tx=120000), info_line(TS_C, False, 60000, 12000)), srv=S17)
check("an end that pushed a candidate and reads no hs_rtt0 is a FAIL; a FAIL elsewhere is still a FAIL", oneend["hsr"]["witness"] == "FAIL" and "s: hs_rtt0 absent" in oneend["hsr"]["detail"]["witness"] and m817(cold=1, info_s=False)["hsr"]["witness"] == "FAIL")
t = score_rows([r])
check("the M HSROW line carries the CAND gauges per end (c/s), the handshake line counts and sw_lag", any(x.startswith("HSROW stage=o1v arm=M s817 r8 ph=0.075 ph_real=0.075(handshake) r0=0.012 ") and " hs_rtt0=12000/12000 hs_us=60000/60000 hs_max_us=60000/60000 rtt0_lo=0/0 rtt0_hi=0/0 rtt0_cold=0/0 hs_tx=120000/0 hs_info=1/1 sw_lag="
                                                                       in x for x in t.splitlines()), [x for x in t.splitlines() if x.startswith("HSROW")])

# ── 3a. the swapping attempt's MEASURED start (ph_real), and a revival row ──


def fake_hsr(ph, ph_real, ret_c, r0_us=12000, gen=1, attempts=9):
    """_hs_row on constructed ends: the client's final [RJ] token with its gauges and the handshake INFO lines stamped so the swapping attempt started ph_real before the restore (negative: after it)."""
    leg = lambda **k: dict({"gen": gen, "deaths": 1, "attempts": 0, "abandoned": 0, "incomings": 0, "hs_rtt0": r0_us, "hs_us": 60000, "hs_max_us": 60000, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0, "hs_tx": 0}, **k)  # noqa: E731
    ends = {"c": {"rj": [{"legs": {0: leg(attempts=attempts, abandoned=attempts - 1, hs_tx=120000)}}]}, "s": {"rj": [{"legs": {0: leg(incomings=1)}}]}}
    row = {"seat": "M", "phase": ph, "ret": {"c": ret_c}}
    s._hs_row(row, ends, info_line(ts_for(ph_real), False, 60000, r0_us), info_line(ts_for(ph_real, end_off=0.001), True, 60000, r0_us), 0, None, T_E17)
    return row["hsr"]


def as_row(h, i):
    return {"arm": "M", "stage": "o1v", "status": "VALID", "seed": str(i), "rep": str(i + 1), "burst": [], "hsr": h}


lagged = [fake_hsr(0.26, 0.16, round(pr.hs_wait(0.16, 0.012) + 0.03, 3)) for _ in range(10)]
h = lagged[0]
grid_e = h["ret_c"] - pr.hs_wait(0.26, 0.012)
check("a swapping attempt that started 0.10 s after its grid tick (grid ph 0.26, real 0.16): W_cand is read at the real phase (rung 0.252 -> 0.092), e_cand 0.03; on the grid phase it would read the rung 0.54 and e_cand -0.158",
      h["ph_src"] == "handshake" and abs(h["ph_real"] - 0.16) < 0.002 and abs(h["W_cand"] - 0.092) < 0.003 and abs(h["e_cand"] - 0.03) < 0.003 and grid_e < s.E_BAND[0] and h["witness"] == "ok" and h["hs_tx"] == "ok", (h, grid_e))
check("... ten such rows read HSPRED HOLDS (window on the grid phase, both ladders read at the real one: W_base 0.839 against W_cand 0.092), and the same rows with e_cand taken on the grid phase (rung 0.54, e_cand -0.158) read NOT SHOWN: neither ladder explains them (REFUTED needs e_base in the band)",
      s.hs_label([as_row(x, i) for i, x in enumerate(lagged)])[0] == "HOLDS" and s.hs_label([as_row(dict(x, e_cand=round(grid_e, 3)), i) for i, x in enumerate(lagged)])[0] == "NOT SHOWN", s.hs_label([as_row(x, i) for i, x in enumerate(lagged)]))
h = fake_hsr(0.06, -0.04, round(0.04 + 0.03, 3))
check("a swapping attempt that started AFTER the restore (ph_real -0.04): W = 0.04 (its Initial goes at once), e_cand 0.03, W_base read there too (also 0.04: both ladders send at once)", abs(h["ph_real"] + 0.04) < 0.002 and abs(h["W_cand"] - 0.04) < 0.002 and abs(h["e_cand"] - 0.03) < 0.003
      and abs(h["W_base"] - 0.04) < 0.003, h)
check("W(ph, r0) generalised: the attempt's own start counts (ph <= 0: wait -ph), and for ph in (0, T_a) it is the old rule", abs(pr.hs_wait(-0.04, 0.012) - 0.04) < 1e-9 and abs(pr.hs_wait(0.0, 0.333)) < 1e-9 and abs(pr.hs_wait(0.075, 0.012) - 0.033) < 1e-9 and abs(pr.hs_wait(1.5, 0.333) - 0.5) < 1e-9)
nol = dict(fake_hsr(0.26, 0.16, 0.12))
cl_ = {"gen": 1, "attempts": 9, "abandoned": 8, "hs_rtt0": 12000, "hs_us": 60000, "hs_tx": 100, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0}
row_ = {"seat": "M", "phase": 0.26, "ret": {"c": 0.12}}
s._hs_row(row_, {"c": {"rj": [{"legs": {0: cl_}}]}, "s": {"rj": [{"legs": {0: dict(cl_, attempts=0, incomings=1)}}]}}, "", "", 0, None, T_E17)
check("without a handshake line the grid phase is used and the row says so (ph_src grid, witness FAIL for the missing line)", row_["hsr"]["ph_src"] == "grid" and row_["hsr"]["ph_real"] is None and row_["hsr"]["witness"] == "FAIL" and abs(row_["hsr"]["W_cand"] - pr.hs_wait(0.26, 0.012)) < 0.002, row_["hsr"])


def row_sb(n, rep, cli, srv):
    blk = fx(n + "-blk.txt")
    m = re.search(r"onset_s=([\d.]+) dur_s=([\d.]+)", blk)
    jit = pr.jitter
    pr.jitter = lambda stage, a, r: (float(m.group(1)), float(m.group(2)))
    try:
        return s.analyse("o1v", "M", "399", str(rep), 0, fx(n + "-drv.out"), cli, srv, blk, neigh=False)[0]
    finally:
        pr.jitter = jit


NB = "sB_o1v_S_s399_r5"      # registration 1's session B, candidate 17c10fbe, a REVIVAL row (both ends back on the old generation: gen 0 at both). Its server's final token reads incomings:1, so incomings is set to 0 here (the brief's revival shape)
srv_rv = fx(NB + "-s.log.gz").replace("incomings:1,", "incomings:0,")
rv = row_sb(NB, 5, cand(fx(NB + "-c.log.gz"), gauges(tx=100000), None), cand(srv_rv, gauges(rtt0=0, tx=0), None))
fin_c, fin_s = s.parse_log(fx(NB + "-c.log.gz"))["rj"][-1]["legs"][0], s.parse_log(srv_rv)["rj"][-1]["legs"][0]
check("a valid REVIVAL row (session B s399: gen 0 and no incoming at the server, one attempt at the client) with the gauges injected (client hs_rtt0 12000, server hs_rtt0 0, no handshake line anywhere): witness ok; the server end is 'not asked'",
      rv["status"] == "VALID" and fin_s["gen"] == 0 and fin_s["incomings"] == 0 and fin_c["gen"] == 0 and fin_c["attempts"] >= 1 and rv["hsr"]["witness"] == "ok" and "s: no candidate, gen 0: not asked" in rv["hsr"]["detail"]["witness"], (rv["status"], rv["hsr"]["detail"], fin_c, fin_s))
rv2 = row_sb(NB, 5, cand(fx(NB + "-c.log.gz"), gauges(rtt0=500, tx=200000), None), cand(srv_rv, gauges(rtt0=0, tx=0), None))
check("... and the client's own rtt0 is still held to the clamp's range on that row (500 us, below 1 ms -> FAIL); at the ceiling (333000) it reads ok with the bind named", rv2["hsr"]["witness"] == "FAIL" and rv2["hsr"]["detail"]["witness"].startswith("c: hs_rtt0 500 us outside"), rv2["hsr"]["detail"])
rv3 = row_sb(NB, 5, cand(fx(NB + "-c.log.gz"), gauges(rtt0=333000, tx=30000), None), cand(srv_rv, gauges(rtt0=0, tx=0), None))
check("... a revival row at the ceiling: witness ok, ceiling ['c'], bind fraction rtt0_hi 0 / 8 attempts at the client (hs_rtt0 = 333000 is the bind, rtt0_hi still 0)", rv3["hsr"]["witness"] == "ok" and rv3["hsr"]["ceiling"] == ["c"] and rv3["hsr"]["bind"] == {"c": 0.0, "s": None}, (rv3["hsr"]["witness"], rv3["hsr"]["ceiling"], rv3["hsr"]["bind"], rv3["hsr"]["detail"]))

# ── 3b. the `[RJ]` token as the engine prints it (raptorpath/src/transport/quic.rs rejoin_readout) ──
FMT = (" leg{id}=gen:{g},deaths:{},attempts:{},abandoned:{},rj_bytes:{},swaps:{},swap_live:{},incomings:{},drained:{},unread_dropped:{},cands:{},displaced:{},hs_rtt0:{},hs_us:{},hs_max_us:{},rtt0_lo:{},rtt0_hi:{},rtt0_cold:{},hs_tx:{},dead_tx:{},dead_rx:{}")
src = os.path.join(HERE, "..", "..", "raptorpath", "src", "transport", "quic.rs")
if os.path.exists(src):
    m_ = re.search(r'" leg\{id\}=gen:\{g\},deaths:[^"]*hs_tx:\{\},dead_tx:\{\},dead_rx:\{\}"', open(src, encoding="utf-8").read())
    check("the format string transcribed here is the engine's (quic.rs rejoin_readout)", bool(m_) and m_.group(0).strip('"') == FMT, m_.group(0) if m_ else "not found")


def engine_line(t, vals, refused=0, leg=0, g=0):
    body = FMT.replace("{id}", str(leg)).replace("{g}", str(g))
    for v in vals:
        body = body.replace("{}", str(v), 1)
    return f"[RJ] t={t}s" + body + f" refused={refused}"


pre = engine_line(30.1, (0,) * 20)      # gen 0, before the first death: the gauges read 0
post = engine_line(89.8, (1, 9, 8, 18791, 1, 0, 0, 0, 0, 1, 0, 12000, 61000, 61000, 0, 0, 0, 120000, 0, 0), g=1)
pl = s.parse_log(pre + "\n" + post + "\n")["rj"]
lg0, lg1 = pl[0]["legs"][0], pl[1]["legs"][0]
check("parse_log reads the engine's format: a gen-0 pre-death line (every gauge 0) and a post-swap line (hs_rtt0 12000, hs_us 61000, hs_tx 120000), refused after the leg", lg0["hs_rtt0"] == 0 and lg0["hs_tx"] == 0 and lg0["gen"] == 0
      and lg1["gen"] == 1 and lg1["attempts"] == 9 and lg1["abandoned"] == 8 and lg1["hs_rtt0"] == 12000 and lg1["hs_us"] == 61000 and lg1["hs_max_us"] == 61000 and lg1["rtt0_lo"] == 0 and lg1["rtt0_hi"] == 0 and lg1["rtt0_cold"] == 0
      and lg1["hs_tx"] == 120000 and lg1["cands"] == 1 and lg1["displaced"] == 0 and pl[1]["refused"] == 0, (lg0, lg1))
check("a BASE token (no gauges) reads the gauges as None, never 0", s.parse_log("[RJ] t=1.0s leg0=gen:0,deaths:1,attempts:1,abandoned:0,rj_bytes:1200,swaps:0,swap_live:0,incomings:0,drained:0,unread_dropped:0,cands:1,displaced:0 refused=0\n")["rj"][0]["legs"][0]["hs_rtt0"] is None)
check("hs_infos reads the engine's INFO line with its ANSI colouring and with none", s.hs_infos(info_line(TS_C, False, 61000, 12000))[0][1:] == (61000, 12000) and s.hs_infos("nothing") == [])

# ── 4. HSPRED's branches on constructed rows ──


def mk(arm, ph, e_cand, w_cand=0.05, w_base=None, witness="ok", hs_tx="ok", seed="1", rep="1", e_base=None, ret_c=0.5, ph_src="handshake", ceiling=(), swapped="pending", inc=None):
    wb = pr.hs_wait(ph, 0.333) if w_base is None else w_base
    return {"arm": arm, "stage": "o1v", "status": "VALID", "seed": seed, "rep": rep, "burst": [],
            "hsr": {"ph": ph, "ret_c": ret_c, "r0": 0.012, "W_cand": w_cand, "W_base": round(wb, 3), "e_cand": e_cand, "e_base": round(0.5 - wb, 3) if e_base is None else e_base, "n_obs": 0, "witness": witness, "hs_tx": hs_tx,
                    "detail": {"witness": "w", "hs_tx": "t"}, "gauges": {e: {k: (0 if k.startswith("rtt0_") else 1) for k in s.HS_FIELDS} for e in "cs"}, "info": {"c": 1, "s": 1}, "sw_lag": 0.0, "ph_src": ph_src, "ceiling": list(ceiling),
                    "bind": {"c": None, "s": None}, "starts": {"c": 9, "s": 1}, "gen_c": 1, "swapped": swapped, "inc_at_ret": inc}}


def rows_of(n, ph=0.25, e=0.05, w_base=0.75, **kw):
    return [mk("M", ph + 0.01 * i, e, w_base=w_base, seed=str(i), rep=str(i + 1), **kw) for i in range(n)]


def label(rows):
    return s.hs_label(rows)[0]


good = rows_of(10)
check("HSPRED HOLDS: 10 valid M rows, 10 in the window, e_cand 0.05 (in [-0.05, 0.15]), the ladders 0.7 apart", label(good) == "HOLDS" and s.hs_label(good)[4] == 0.7, s.hs_label(good))
check("HSPRED HOLDS at the minimum: 6 window rows among 10 valid, the other 4 outside the window", label(rows_of(6) + rows_of(4, ph=1.2)) == "HOLDS", s.hs_label(rows_of(6) + rows_of(4, ph=1.2)))
# the unit cases of the rule order (a)-(f); e_cand follows the ladder the row's return followed: on the COLD ladder it reads +(W_base - W_cand) + c, not minus
W_B, W_C = 0.45, 0.05      # the ladders at the window rows' phase: a 0.40 s separation
cold = rows_of(10, e=round(W_B - W_C + 0.05, 3), w_base=W_B, e_base=0.05)
lab_, _, mc_, mb_, sep_, why_ = s.hs_label(cold)
check("(a) CAND on its own ladder (e_cand 0.05, e_base -0.25): HOLDS", label(rows_of(10)) == "HOLDS")
check("(b) CAND on the COLD ladder (e_cand = +(W_base - W_cand) + c = +0.45, e_base 0.05 inside the band): REFUTED, the reason names the cold ladder", lab_ == "REFUTED" and mc_ == 0.45 and mb_ == 0.05 and "cold ladder explains" in why_[0], (lab_, mc_, mb_, why_))
neither = s.hs_label(rows_of(10, e=0.4, e_base=-0.3, w_base=W_B))
check("(c) neither ladder (e_cand 0.4, e_base -0.3): NOT SHOWN, the reason `neither ladder`", neither[0] == "NOT SHOWN" and neither[5][0].startswith("neither ladder"), neither)
cb_rows = rows_of(9) + [mk("M", 0.30, 0.05, w_base=0.75, seed="9", rep="10", ceiling=("c",))]
cbl = s.hs_label(cb_rows)
check("(d) a ceiling bind on ONE row among HOLDS rows: NOT SHOWN with the token CEILING-BIND, the row named and the bind fraction per end printed", cbl[0] == "NOT SHOWN" and cbl[5][0].startswith("CEILING-BIND: 1 row(s)") and "s9 r10 (c)" in cbl[5][0]
      and "rtt0_hi/attempts at the client 0/90=0.000" in cbl[5][0] and "rtt0_hi/cands at the server 0/10=0.000" in cbl[5][0], cbl)
rv_rows = rows_of(5) + [mk("M", 0.30 + 0.01 * i, 0.05, w_base=0.75, seed=f"r{i}", rep=str(20 + i), ph_src="grid") for i in range(3)]
check("(e) revival rows (ph_src grid: no handshake line, no measured start) in the window do not count: 5 + 3 revival rows read 5 window rows (NOT SHOWN, minimum 6); 6 real rows beside 3 revival rows with e_cand 0.9 still HOLD",
      len(s.hs_window(rv_rows)[0]) == 5 and s.hs_window(rv_rows)[1] == 3 and label(rv_rows + rows_of(10, ph=1.2)[:2]) == "NOT SHOWN"
      and label(rows_of(6) + [mk("M", 0.30 + 0.01 * i, 0.9, w_base=0.75, seed=f"r{i}", rep=str(20 + i), ph_src="grid") for i in range(3)] + rows_of(1, ph=1.2)) == "HOLDS", (s.hs_window(rv_rows)[1], s.hs_label(rv_rows)[5]))
f_ends = lambda srv: {"c": {"rj": [{"legs": {0: {"gen": 1, "attempts": 9, "abandoned": 8, "hs_rtt0": 12000, "hs_us": 60000, "hs_tx": 120000, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0}}}]}, "s": {"rj": [{"legs": {0: srv}}]}}      # noqa: E731
f_row = {"seat": "M", "phase": 0.26, "ret": {"c": 0.12}}
s._hs_row(f_row, f_ends({"gen": 0, "incomings": 2, "cands": 0, "hs_rtt0": 0, "hs_us": 0, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0}), info_line(ts_for(0.16), False, 60000, 12000), "", 0, None, T_E17)
check("(f) a server with incomings 2 but cands 0 and hs_rtt0 0 is NOT asked (an Incoming alone is not a candidate): witness ok", f_row["hsr"]["witness"] == "ok" and "s: no candidate, gen 0: not asked" in f_row["hsr"]["detail"]["witness"], f_row["hsr"]["detail"])
f_row = {"seat": "M", "phase": 0.26, "ret": {"c": 0.12}}
s._hs_row(f_row, f_ends({"gen": 0, "incomings": 2, "cands": 1, "hs_rtt0": 0, "hs_us": 0, "rtt0_lo": 0, "rtt0_hi": 0, "rtt0_cold": 0}), info_line(ts_for(0.16), False, 60000, 12000), "", 0, None, T_E17)
check("... but with cands 1 and hs_rtt0 0 the server IS asked: FAIL", f_row["hsr"]["witness"] == "FAIL" and "s: hs_rtt0 0 at an end that started a candidate" in f_row["hsr"]["detail"]["witness"], f_row["hsr"]["detail"])
edge = s.hs_label(rows_of(10, e=-0.06))
check("the band's edges: median e_cand -0.06 and 0.16 are outside it (NOT SHOWN, neither ladder, when e_base is outside too; REFUTED when e_base is inside), -0.05 and 0.15 inside (HOLDS)",
      label(rows_of(10, e=-0.06)) == "NOT SHOWN" and label(rows_of(10, e=0.16)) == "NOT SHOWN" and label(rows_of(10, e=-0.06, e_base=0.0)) == "REFUTED" and label(rows_of(10, e=0.16, e_base=0.0)) == "REFUTED" and label(rows_of(10, e=-0.05)) == "HOLDS" and label(rows_of(10, e=0.15)) == "HOLDS")
check("rule 7 reads the cold ladder's band on the same window rows: e_base 0.15 / -0.05 (edges, in) -> REFUTED; 0.16 -> NOT SHOWN", label(rows_of(10, e=0.4, e_base=0.15)) == "REFUTED" and label(rows_of(10, e=0.4, e_base=-0.05)) == "REFUTED" and label(rows_of(10, e=0.4, e_base=0.16)) == "NOT SHOWN")
check("HSPRED NOT SHOWN: 5 window rows (with 10 valid rows)", label(rows_of(5) + rows_of(5, ph=1.2)) == "NOT SHOWN" and "5 window rows" in s.hs_label(rows_of(5) + rows_of(5, ph=1.2))[5][0])
check("HSPRED NOT SHOWN: the ladders do not separate (rtt0 40 ms at ph 0.40: W_base - W_cand = 0.2 < 0.25), whatever e_cand reads", label(rows_of(10, ph=0.40, e=0.05, w_base=0.25)) == "NOT SHOWN" and "do not separate" in s.hs_label(rows_of(10, ph=0.40, w_base=0.25))[5][0]
      and label(rows_of(10, ph=0.40, e=0.9, w_base=0.25)) == "NOT SHOWN")
check("HSPRED NOT SHOWN: fewer than the 10 valid M rows (9)", label(rows_of(9)) == "NOT SHOWN")
check("HSPRED REFUTED: one witness FAIL among otherwise HOLDS rows", label(rows_of(9) + [mk("M", 0.3, 0.05, witness="FAIL", seed="9", rep="10")]) == "REFUTED")
check("HSPRED REFUTED: one hs_tx FAIL among otherwise HOLDS rows", label(rows_of(9) + [mk("M", 0.3, 0.05, hs_tx="FAIL", seed="9", rep="10")]) == "REFUTED")
check("a FAIL (rule 1) comes before a ceiling bind (rule 3); an UNKNOWN (rule 2) before it too", label(rows_of(8) + [mk("M", 0.3, 0.05, seed="8", rep="9", ceiling=("c",)), mk("M", 0.3, 0.05, hs_tx="FAIL", seed="9", rep="10")]) == "REFUTED"
      and "UNKNOWN" in s.hs_label(rows_of(8) + [mk("M", 0.3, 0.05, seed="8", rep="9", ceiling=("c",)), mk("M", 0.3, 0.05, witness="UNKNOWN", seed="9", rep="10")])[5][0])
check("HSPRED NOT SHOWN: one witness UNKNOWN (or hs_tx UNKNOWN) among otherwise HOLDS rows; a FAIL beside it still REFUTES", label(rows_of(9) + [mk("M", 0.3, 0.05, witness="UNKNOWN", seed="9", rep="10")]) == "NOT SHOWN"
      and label(rows_of(9) + [mk("M", 0.3, 0.05, hs_tx="UNKNOWN", seed="9", rep="10")]) == "NOT SHOWN" and label(rows_of(8) + [mk("M", 0.3, 0.05, witness="UNKNOWN", seed="8", rep="9"), mk("M", 0.3, 0.05, hs_tx="FAIL", seed="9", rep="10")]) == "REFUTED")
check("a void M row is not counted (valid rows only); B rows never enter HSPRED", label(good + [dict(mk("M", 0.3, 9.0, witness="FAIL"), status="VOID-SHORT")]) == "HOLDS" and label(good + [mk("B", 0.3, None, w_base=0.7)]) == "HOLDS")
check("rows outside the window do not move m_cand: e_cand 0.9 at ph 1.2 beside 6 window rows at 0.05", label(rows_of(6) + rows_of(4, ph=1.2, e=0.9)) == "HOLDS")


def bind_line(rows):
    out = []
    s.hs_lines(rows, out.append)
    return "".join(x for x in out if x.startswith("HSBIND"))


lines = io.StringIO()
bpairs = [mk("B", 0.25 + 0.01 * i, None, w_base=0.7, seed=str(i), rep=str(i + 1), ret_c=1.3, swapped="pending", inc=2 if i < 3 else 1) for i in range(4)]
s.hs_lines(good + bpairs + [mk("B", 0.3, None, w_base=0.7, seed="b", rep="1")], lambda x: print(x, file=lines))
lv = lines.getvalue()
check("hs_lines prints HSPRED with window, excluded_revival, m_cand, m_base and sep, and HSBASE with the 12 ms reading", "HSPRED stage=o1v HOLDS window=10 excluded_revival=0 m_cand=0.05 m_base=-0.25 sep=0.7" in lv and "HSBASE stage=o1v window=5 m_base=-0.2 m_cand_at_12ms=" in lv, lv)
check("HSBIND is printed on every session, binding or not (here: none), with the per-end fraction; and when a row binds it says so", "HSBIND stage=o1v valid_m=10 ceiling_rows=0 client_rtt0_hi/attempts=0/90=0.000 server_rtt0_hi/cands=0/10=0.000 binding=no" in lv
      and "binding=yes" in bind_line(cb_rows), [x for x in lv.splitlines() if x.startswith("HSBIND")])
check("HSINC per arm: M 10 valid rows swapped pending, none with inc_at_ret >= 2; B 5 valid, 4 pending, 3 of them with inc_at_ret 2", "HSINC stage=o1v arm=M valid=10 swapped_pending=10 swapped_next=0 inc_ge2=0" in lv and "HSINC stage=o1v arm=B valid=5 swapped_pending=5 swapped_next=0 inc_ge2=3" in lv, [x for x in lv.splitlines() if x.startswith("HSINC")])
check("HSPAIR: over the window groups (CAND row in the window, seeds 0-3 have a BASE row) the median of BASE ret_c - CAND ret_c = 1.3 - 0.5 = 0.8, rows listed", "HSPAIR stage=o1v window_groups=4 median_base_minus_cand=0.8 rows=s0:0.8,s1:0.8,s2:0.8,s3:0.8" in lv, [x for x in lv.splitlines() if x.startswith("HSPAIR")])
check("the HSROW lines carry swapped and inc_at_ret on both arms, and the M ones the ceiling bind fraction", "swapped=pending inc_at_ret=2" in lv and any(x.startswith("HSROW stage=o1v arm=M ") and x.endswith("rtt0_hi_bind=-/- ceiling=none swapped=pending inc_at_ret=- rtt_pre=-/- latch_d=-/-") for x in lv.splitlines()), [x for x in lv.splitlines() if x.startswith("HSROW")][:2])

# ── 4b. the neighbour pin's witness (blackout_inject.py --neigh-pin): `[NEIGH]` lines at the restore, one per namespace, every one PERMANENT, else VOID-WITNESS ──
import stub_rows_rejoin as g  # noqa: E402


def stub_row(arm, defects=(), session="rejoin-5"):
    pr.activate(session)
    try:
        r = g.make_row("o1v", arm, "101", defects, rep=1)
        return r, s.analyse("o1v", arm, "101", "1", r["rc"], r["drv"], r["cli"], r["srv"], r["blk"])[0]
    finally:
        pr.activate("rejoin-5")


r_m, row_m = stub_row("M")
bk = s.parse_blk(r_m["blk"])
check("a rejoin-5 stub row stamps the pin and one `[NEIGH] ... state=PERMANENT` per namespace at the restore; parse_blk reads them; the row is VALID",
      r_m["blk"].count("[NEIGHPIN] ") == 2 and r_m["blk"].count("[NEIGH] ns=") == 2 and bk["neigh"] == [{"ns": "cli", "state": "PERMANENT"}, {"ns": "srv", "state": "PERMANENT"}] and row_m["status"] == "VALID" and s.neigh_problems(bk) == "", (row_m["status"], row_m["void_why"], r_m["blk"][-600:]))
check("... on both arms (B too: the pin is a property of the rig, not of the seat)", stub_row("B")[1]["status"] == "VALID" and "[NEIGH] ns=cli" in stub_row("B")[0]["blk"])
for d, why in (("neighstale", "cli STALE"), ("neighfailed", "srv FAILED"), ("neighmissing", "no [NEIGH] line")):
    for arm in ("M", "B"):
        rr = stub_row(arm, (d,))[1]
        check(f"{arm} row with defect {d}: VOID-WITNESS naming `{why}` (the existing void, replaced under the existing cap)", rr["status"] == "VOID-WITNESS" and why in rr["void_why"], (rr["status"], rr["void_why"]))
mk_blk = lambda *lines: s.parse_blk(chr(10).join(lines))  # noqa: E731
states = {st: s.neigh_problems(mk_blk(f"[NEIGH] ns=cli dev=cli0 peer=10.77.0.2 state={st} lladdr=aa", "[NEIGH] ns=srv dev=srv0 peer=10.77.0.1 state=PERMANENT lladdr=bb")) for st in ("PERMANENT", "REACHABLE", "STALE", "FAILED", "INCOMPLETE", "DELAY", "MISSING")}
check("[NEIGH] parse: PERMANENT passes; REACHABLE, STALE, FAILED, INCOMPLETE, DELAY, MISSING (no entry) each void at either end; a missing line for one namespace voids; no line at all voids",
      states["PERMANENT"] == "" and all(v for k, v in states.items() if k != "PERMANENT") and s.neigh_problems(mk_blk("[NEIGH] ns=srv dev=srv0 peer=x state=PERMANENT lladdr=bb")) == "no [NEIGH] line for the cli namespace"
      and s.neigh_problems(mk_blk("[NEIGH] ns=cli dev=cli0 peer=x state=PERMANENT lladdr=aa", "[NEIGH] ns=srv dev=srv0 peer=x state=STALE lladdr=bb")).endswith("srv STALE") and s.neigh_problems(mk_blk("[BLACKOUT] start wall=1")).startswith("no [NEIGH] line"), states)
check("the replay of rows stored before the pin (no [NEIGH] line) must opt out (neigh=False); the default in rejoin-5 reads them VOID-WITNESS",
      s.analyse("o1v", "B", "997", "1", 0, fx("rj4_o1v_M_s997_r1-drv.out"), fx("rj4_o1v_M_s997_r1-c.log.gz"), fx("rj4_o1v_M_s997_r1-s.log.gz"), fx("rj4_o1v_M_s997_r1-blk.txt"))[0]["status"] == "VOID-WITNESS")
for sess in ("rejoin-3", "rejoin-4"):
    rr, rw = stub_row("M", session=sess)
    check(f"{sess}: its stub rows carry no [NEIGH] / [NEIGHPIN] stamp and are not read for one (the pin is rejoin-5 only): VALID", "[NEIGH" not in rr["blk"] and rw["status"] == "VALID", (rw["status"], rw["void_why"]))

# ── 5. final ──
fs_ = []


def final_text(stage_label, hspred):
    f = tempfile.NamedTemporaryFile("w", suffix=".txt", delete=False, encoding="utf-8")
    f.write(f"REJOINSTAGE stage=o1v arm=M {stage_label}\n" + (f"HSPRED stage=o1v {hspred} window=8 m_cand=0.05 m_base=-0.3 sep=0.6\n" if hspred else ""))
    f.close()
    fs_.append(f.name)
    buf = io.StringIO()
    s.final([f.name], buf, "rejoin-5")
    return buf.getvalue()


o = final_text("HOLDS", "HOLDS")
check("final: both HOLD -> REJOINFINAL HOLDS, the HSPRED line, MERGE-RULE rejoin-hs=MERGE, no PROMOTION lines", "REJOINFINAL HOLDS o1v=HOLDS" in o and "HSPRED stage=o1v HOLDS window=8" in o and "MERGE-RULE rejoin-hs=MERGE" in o and "PROMOTION" not in o, o)
o = final_text("HOLDS", "REFUTED")
check("final: HSPRED REFUTED -> NO-MERGE", "MERGE-RULE rejoin-hs=NO-MERGE" in o, o)
o = final_text("REFUTED", "HOLDS")
check("final: the owner lines REFUTED -> NO-MERGE", "MERGE-RULE rejoin-hs=NO-MERGE" in o, o)
o = final_text("HOLDS", "NOT SHOWN")
check("final: HSPRED NOT SHOWN -> ASK, with the reason", "MERGE-RULE rejoin-hs=ASK (REJOINFINAL HOLDS, HSPRED NOT SHOWN)" in o, o)
o = final_text("NOT SHOWN", "HOLDS")
check("final: the owner lines NOT SHOWN -> ASK", "MERGE-RULE rejoin-hs=ASK" in o, o)
o = final_text("HOLDS", None)
check("final: no HSPRED line -> UNREAD, ASK", "HSPRED stage=o1v UNREAD" in o and "MERGE-RULE rejoin-hs=ASK" in o, o)
for f in fs_:
    os.unlink(f)
# freeze hardening (review rvhs REVIEW2): the latch's reading, step 7 under a held packet, the smoke row's handshake lines
r_ = m817()
rp_, ld_ = r_["hsr"]["rtt_pre"], r_["hsr"]["latch_d"]
check("the latch's reading: an M row prints each end's last published wire RTT before the onset (rtt_pre, ms) against its hs_rtt0 (latch_d = hs_rtt0 - rtt_pre); s817 injected at 12 ms reads its fixture's pre-onset wrtt at both ends",
      isinstance(rp_["c"], int) and isinstance(rp_["s"], int) and ld_["c"] == round(12.0 - rp_["c"], 1) and ld_["s"] == round(12.0 - rp_["s"], 1)
      and any(" rtt_pre=" in x and " latch_d=" in x for x in score_rows([r_]).splitlines() if x.startswith("HSROW stage=o1v arm=M s817")), (rp_, ld_))
held = rows_of(10, e=0.4, e_base=0.05, inc=2)
lab_h, _, _, _, _, why_h = s.hs_label(held)
check("step 7 refutes only when no CAND row read inc_at_ret >= 2: the cold ladder explaining the rows with a held packet under the pin reads NOT SHOWN (named); with inc_at_ret 1 it is REFUTED",
      lab_h == "NOT SHOWN" and "inc_at_ret >= 2" in why_h[0] and label(rows_of(10, e=0.4, e_base=0.05, inc=1)) == "REFUTED", (lab_h, why_h))
check("the CAND smoke row needs ph_src handshake and a handshake line at both ends: s817 passes; without the server's line, without the client's (grid phase) it fails",
      s.hs_smoke_lines(m817()["hsr"]) is None and "hs_info 1/0" in (s.hs_smoke_lines(m817(info_s=False)["hsr"]) or "") and "ph_src grid" in (s.hs_smoke_lines(m817(info_c=False)["hsr"]) or ""),
      (s.hs_smoke_lines(m817(info_s=False)["hsr"]), s.hs_smoke_lines(m817(info_c=False)["hsr"])))
pr.activate("rejoin-3")
print("ALL OK" if fails == 0 else f"FAILED {fails}")
sys.exit(1 if fails else 0)
