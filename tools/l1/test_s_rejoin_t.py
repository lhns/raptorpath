#!/usr/bin/env python3
"""Tests of s_rejoin_t.py (stage T of the leg-rejoin guard) on synthetic ledgers: the stage label follows from the clauses, a violated clause REFUTES, an unread one reads NOT SHOWN, a cut ledger is never HOLDS."""
import hermetic  # noqa: F401  (Amendment 1: no launch env leaks into a test)
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402
import s_rejoin_t as st  # noqa: E402

FAILS = 0


def check(name, ok, detail=""):
    global FAILS
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f" -- {detail}"))
    FAILS += 0 if ok else 1


def inv(seat, hint, reps=5, done=5, fail=False, rj="-", pipe=None, mach=("1", "1", "bbr_rs", "bbr_rs")):
    ln = [f"TRJSEAT seat={seat} hint={hint}", f"TUNARM label={seat}-{hint} cell=c2 hint={hint} bytes=1 reps={reps}", "TUNSHA " + "a" * 64]
    if fail:
        ln += ["TUN-BRINGUP-FAIL label=x", "TUNARM-DONE label=x reps=0"]
    else:
        p = pipe or f"window/Rlc/{hint}"
        ln += [f"TUNPIPE cli={p} srv={p}"]
        ln += [f"TUNREP label=x rep={r} rc=0 " + '{"bytes": 1, "mbps": 9.0}' if r <= done else f'TUNREP label=x rep={r} rc=1 {{"nodata": true}}' for r in range(1, reps + 1)]
        ln += [f"TUNARM-DONE label=x reps={done}"]
    ln += [f"TRJEND seat={seat} hint={hint} rc=0", f"TRJRJ seat={seat} hint={hint} cli={rj} srv=-"]
    if mach:
        ln += [f"TRJMACH seat={seat} hint={hint} cli_gate={mach[0]} srv_gate={mach[1]} cli_cc={mach[2]} srv_cc={mach[3]}"]
    return ln


def mix(c, s, up=0, reps=0, mc=0, ms=1, rjc="-", rjs="-"):
    return [f"TRJMIX cli={c} srv={s}", f"TRJMIXREAD cli={c} srv={s} up={up} reps={reps} mismatch_cli={mc} mismatch_srv={ms} text=protocol_version_mismatch rj_cli={rjc} rj_srv={rjs}"]


def good():
    ln = []
    for h in pr.T_HINTS:
        ln += inv("B", h) + inv("S", h)
    for c, s in pr.T_MIXED:
        ln += mix(c, s)
    return ln + ["TRJDONE x", "LD-BATTERY-DONE"]


def label(lines):
    p = "\n".join(lines) + "\n"
    f = os.path.join(os.environ.get("TMPDIR", "/tmp"), "srt-test.log")
    open(f, "w").write(p)
    o = io.StringIO()
    rc = st.score(f, o)
    s = o.getvalue()
    lab = [x for x in s.splitlines() if x.startswith("REJOINSTAGE")]
    return rc, lab[0].split(" ", 2)[2].split(" -- ")[0] if lab else None, s


def replace(lines, old, new):
    return [new if x == old else x for x in lines]


rc, lab, s = label(good())
check("a clean ledger HOLDS (4 invocations x5 reps, both mixed pairs refused with the text)", rc == 0 and lab == "HOLDS" and s.count("REJOINCLAUSE") == 10, (lab, s[-400:]))
g = good()
i = g.index("TRJSEAT seat=S hint=auto")
g2 = [x for x in g]
g2[i:i + len(inv("S", "auto"))] = inv("S", "auto", done=4)
check("S completing fewer reps than B REFUTES (completes/auto)", label(g2)[1] == "REFUTED")
g2[i:i + len(inv("S", "auto"))] = inv("S", "auto", fail=True)
check("S failing to bring the tunnel up where B did REFUTES", label(g2)[1] == "REFUTED" and "ABORT-BRINGUP-T seat=S hint=auto" in label(g2)[2])
g2[i:i + len(inv("S", "auto"))] = inv("S", "auto", rj="2")
check("[RJ] refused > 0 on a same-version pair REFUTES", label(g2)[1] == "REFUTED")
g2[i:i + len(inv("S", "auto"))] = inv("S", "auto", pipe="window/Rlc/bulk")
check("a TUNPIPE on another hint REFUTES", label(g2)[1] == "REFUTED")
g3 = good()
j = g3.index("TRJMIX cli=B srv=S")
g3[j:j + 2] = mix("B", "S", up=1, reps=1)
check("a mixed pair that carried a tunnel REFUTES", label(g3)[1] == "REFUTED")
g3[j:j + 2] = mix("B", "S", ms=0)
check("a mixed pair without a refusal text and without [RJ] refused NOT SHOWN (unattributed)", label(g3)[1] == "NOT SHOWN")
g3[j:j + 2] = mix("B", "S", ms=0, rjs="1")
check("... but [RJ] refused >= 1 on the S end alone reads the refusal", label(g3)[1] == "HOLDS")
g4 = good()[:-2]
check("a ledger without TRJDONE is NOT SHOWN, never HOLDS", label(g4)[1] == "NOT SHOWN")
g5 = good()
for k in (g5.index("TRJSEAT seat=B hint=auto"), g5.index("TRJSEAT seat=S hint=auto")):
    pass
g5 = [x for x in good()]
a = g5.index("TRJSEAT seat=B hint=auto")
g5[a:a + len(inv("B", "auto"))] = inv("B", "auto", fail=True)
b = g5.index("TRJSEAT seat=S hint=auto")
g5[b:b + len(inv("S", "auto"))] = inv("S", "auto", fail=True)
check("neither seat bringing the tunnel up is NOT SHOWN (no transfer read)", label(g5)[1] == "NOT SHOWN")
# the machine witness: every invocation ran the shipped default (gate 1, bbr_rs at both ends); a disagreement is VOID-MACHINE-ROW (the hint reads NOT SHOWN, nothing else of it is taken)
rc, lab, s_ = label(good())
check("a clean ledger reads machine/auto and machine/realtime ok (the default machine at both ends of every invocation)", "REJOINCLAUSE stage=t machine/auto=ok" in s_ and "machine/realtime=ok" in s_ and "VOID-MACHINE-ROW=0" in s_, s_[-400:])
for what, kw in (("a gate echo of 0 on S's client", {"mach": ("0", "1", "bbr_rs", "bbr_rs")}), ("a gate echo of 0 on S's server", {"mach": ("1", "0", "bbr_rs", "bbr_rs")}),
                 ("stock BBR on S's server", {"mach": ("1", "1", "bbr_rs", "bbr")}), ("both controllers echoed", {"mach": ("1", "1", "both", "bbr_rs")}), ("no [GATES] read (`-`)", {"mach": ("-", "1", "bbr_rs", "bbr_rs")}), ("no TRJMACH line", {"mach": None})):
    gm = good()
    k = gm.index("TRJSEAT seat=S hint=auto")
    gm[k:k + len(inv("S", "auto"))] = inv("S", "auto", **kw)
    rc, lab, s_ = label(gm)
    check(f"{what}: VOID-MACHINE-ROW, the hint auto reads NOT SHOWN (never HOLDS, not REFUTED), its completes / pipe / refused clauses are not taken", lab == "NOT SHOWN" and "machine/auto=UNREAD VOID-MACHINE-ROW: S:" in s_ and "completes/auto" not in s_ and "REJOINVOIDS stage=t VOID-MACHINE-ROW=1" in s_, (lab, s_[-500:]))
gm = good()
k = gm.index("TRJSEAT seat=B hint=realtime")
gm[k:k + len(inv("B", "realtime"))] = inv("B", "realtime", mach=("0", "0", "bbr", "bbr"))
rc, lab, s_ = label(gm)
check("the B seat's invocation is read too: a legacy B (gate 0, stock BBR) voids the hint (B: ...)", lab == "NOT SHOWN" and "machine/realtime=UNREAD VOID-MACHINE-ROW: B:" in s_, s_[-400:])
check("the budget and session tables name stage T: rejoin-2 = t then o2 o2s o1s o1v, every stage reachable in order within its hard offset", pr.stages("rejoin-2") == ["t", "o2", "o2s", "o1s", "o1v"] and all(left >= mn for _, left, mn in pr.reachable("rejoin-2")), pr.reachable("rejoin-2"))
check("rejoin-2's worst case (12527 s = rejoin-1's 11327 + stage T's 1200) fits its hard offset 14400 s (the rule: + 1200 s reserve, rounded up to 1200 s) with the registered margin; rejoin-1 is 11327 s / 13200 s",
      pr.worst_s("rejoin-2") == 12527 == pr.worst_s("rejoin-1") + pr.T_WORST_S and pr.worst_s("rejoin-1") == 11327 and pr.HARD_OFFSET_S["rejoin-2"] == 14400 == pr.offset_rule_s(pr.worst_s("rejoin-2")) and pr.HARD_OFFSET_S["rejoin-1"] == 13200
      and pr.HARD_OFFSET_S["rejoin-2"] - pr.worst_s("rejoin-2") >= pr.HARD_RESERVE_S and pr.HARD_OFFSET_S["rejoin-2"] < pr.SESSION_CAP_S)
check("rejoin-2's typical / rehearsal seconds: 10238 / 5082 (rejoin-1's 9038 / 4662 + stage T's 1200 / 420); the rehearsal stays inside its 7200 s offset (rule: 5082 + 1200 rounded up)", pr.typical_s("rejoin-2") == 10238 and pr.rehearsal_s("rejoin-2") == 5082 and pr.rehearsal_s("rejoin-1") == 4662 and pr.rehearsal_s("rejoin-2") <= pr.HARD_OFFSET_S["rejoin-2-rehearsal"])
print("ALL OK" if not FAILS else f"FAILED {FAILS}")
sys.exit(1 if FAILS else 0)
