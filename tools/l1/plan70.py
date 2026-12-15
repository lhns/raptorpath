#!/usr/bin/env python3
"""Status 70 (docs/derivations/reg-c8-store-place.md): ONE session, plan 70a, on main's own release binary with env-only arms: c8-100 store pool x controller, 36 rows in 6 Williams-balanced groups.
ONE table module for the battery and the scorer (s70_score.py): the battery asks `armspec` for every row's bytes / timeout / hint / env.

    plan70.py plan <70a|70r> [smoke]        the table, `cell store arm seed rep` per line (70r = the 4 rehearsal rows; smoke = the 2 smoke rows)
    plan70.py count <70a|70r> [smoke]       the number of rows the table holds
    plan70.py armspec <cell> <arm>          `BYTES TIMEOUT_S HINT ENV...`
    plan70.py replace <ledger> <cell> <arm> <seed> <rep>   prints the reason and returns 0 iff the slot's rows so far are exactly one and replaceable (once only)
    plan70.py voided <ledger>               the slots whose only row is replaceable, one `cell store arm seed rep reason` per line (the end-of-stage replacement list)
    plan70.py groupok <rows> <left_s>       rc 0 iff a group of <rows> rows may start with <left_s> seconds left (the group-start stopper)
    plan70.py check <70a> <ledger>          rc 0 iff the battery finished and the ledger holds a row for every slot (or for the completed groups of a truncated session)
    plan70.py grouprows                     the rows of one group
    plan70.py budget <70a|70r>              the budget guard, seconds

Arms: `P<pool>` (RWM_STORE_PATH_POOL, nothing at the shipped 2048) and `RP<pool>` (the same + RWM_QUIC_CC=bbr_rs) at c8-100. RWM_RTOBS / RWM_RDIAG / the timeout are the battery's instrument
env. Main has no RWM_SLAW: nothing here reads it."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

C8 = "c8-100"
BYTES = 600_000_000
SHIPPED_POOL = 2048
GROUPS = ((42, 1), (7, 1), (42, 2), (7, 2), (42, 3), (7, 3))      # (seed, rep): the six session groups
ARMS_A = ("P2048", "P1536", "P1024", "RP2048", "RP1536", "RP1024")
WILLIAMS = (0, 1, 5, 2, 4, 3)
TIMEOUT = 150
ROW_S = 165                                      # the group-start stopper: seconds a row may take
BUDGET_S = {"70r": 3600, "70a": 7500}            # refuse launch with less than this to LD_HARD (A: 40 x 165 + 900)
SMOKE = [(C8, "def", "RP1536", "42", 1), (C8, "def", "P1536", "42", 1)]
REHEARSAL = [(C8, "def", a, "42", 1) for a in ("P2048", "RP2048", "P1536", "RP1024")]
REPS_CAP70 = None      # test_stubrun's fast mode caps the groups (None = the registered design)


def arm_parse(arm):
    """`P1536` -> ('P', 1536); `RP1024` -> ('RP', 1024); anything else -> (None, None)."""
    m = re.fullmatch(r"(RP|P)(\d+)", arm or "")
    return (m.group(1), int(m.group(2))) if m else (None, None)


def valid_arm(arm):
    return arm in ARMS_A


def valid_slot(cell, arm):
    return valid_arm(arm) and cell == C8


def all_arms():
    return list(ARMS_A)


def arm_pool(arm):
    """The RWM_STORE_PATH_POOL the arm's [GATES] echo must read (2048 = the shipped value, nothing set)."""
    return arm_parse(arm)[1]


def arm_rs(arm):
    return arm_parse(arm)[0] == "RP"


def arm_bytes(arm):
    return BYTES


def arm_timeout(arm):
    return TIMEOUT


def arm_hint(arm):
    return "bulk"


def arm_env(arm):
    kind, n = arm_parse(arm)
    if kind is None:
        raise ValueError("unknown arm %s" % arm)
    env = ["RWM_QUIC_CC=bbr_rs"] if kind == "RP" else []
    if n != SHIPPED_POOL:
        env.append("RWM_STORE_PATH_POOL=%d" % n)
    return env


# ── tables ──
def williams_rows(g):
    return [ARMS_A[(b + g) % 6] for b in WILLIAMS]


def table():
    return [(C8, "def", a, str(sd), rp) for g, (sd, rp) in enumerate(GROUPS[:len(GROUPS) if REPS_CAP70 is None else REPS_CAP70]) for a in williams_rows(g)]


def plan(name, which=None, smoke=False, rehearsal=False):
    """name 70a | 70r; which None | 'smoke'."""
    if rehearsal or name == "70r":
        return list(REHEARSAL)
    if name != "70a":
        raise ValueError(name)
    return list(SMOKE) if (smoke or which == "smoke") else table()


def group_rows():
    return len(williams_rows(0))


def expect_rows(name):
    return len(plan(name))


def budget(name):
    return BUDGET_S[name]


def group_ok(rows, left_s):
    """The group-start stopper: a group of `rows` rows starts only with at least rows x ROW_S seconds left to LD_HARD."""
    return left_s >= rows * ROW_S


# ── row witnesses ──
FWD = re.compile(r"^\[FWDENV\] (.*)$")


def fwdenv(drv):
    """The last `[FWDENV] <TENV>` line of the driver output -> its token list, or None."""
    hit = [m.group(1) for ln in drv or [] for m in [FWD.match(ln.strip())] if m]
    return hit[-1].split() if hit else None


def cc_echo(lines):
    """-> (stock, brs, qcc_lines) of one end's log."""
    import bbr48_score as b48
    return (any(b48.STOCK_ECHO in ln for ln in lines or []), any(b48.BRS_ECHO in ln for ln in lines or []), sum(1 for ln in lines or [] if ln.startswith("[QCC]")))


def row_problems(cell, arm, cli, srv, drv, sha=None, sha_want=None):
    """The row's witnesses (a failing one VOIDs the row): [GATES] on both ends (RWM_DIAG=1, RWM_COPA_FEED=0 or absent, RWM_HOFF_GATE=0, RWM_STORE unset, the pool echo as requested), the controller echo (P rows:
    quinn's BBR, no burst-robust echo, no [QCC] block; RP rows: burst-robust, a [QCC] block, RWM_BBR_PROBERTT_ROUNDS=1 on the client), the [FWDENV] line (RWM_QUIC_CC=bbr_rs iff RP, the pool exactly, no RWM_STORE, no RWM_PLACE_T), and the one
    seat's binary."""
    import l1common as lc
    import place38_parse as pp
    if not valid_slot(cell, arm):
        return [f"unknown-arm-{arm}-at-{cell}"]
    p = []
    pool = arm_pool(arm)
    for side, lines in (("cli", cli), ("srv", srv)):
        d = lc.gate_tok(lines, "RWM_DIAG")
        if d != "1":
            p.append(f"gate-diag-{side}={d} (want 1)")
        s = lc.gate_tok(lines, "RWM_STORE")
        if s not in (None, "unset"):
            p.append(f"gate-store-{side}={s} (want unset)")
        h = lc.gate_tok(lines, "RWM_HOFF_GATE")
        if h != "0":
            p.append(f"gate-hoff-{side}={h} (want 0)")
        # RWM_COPA_FEED was deleted from the engine (untangle D2): a build that no longer prints it ran the
        # feed-off machine by construction; a BASE seat prints it, and 1 voids the row.
        c = lc.gate_tok(lines, "RWM_COPA_FEED")
        if c not in (None, "0"):
            p.append(f"gate-copa-feed-{side}={c} (want 0 or absent)")
        tok, info = pp.pool_echo56(lines)
        if tok != str(pool):
            p.append(f"gate-pool-{side}={tok} (want {pool})")
        if side == "cli" and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
        if side == "srv" and info is not None and info != pool:
            p.append(f"pool_per_path-{side}={info} (want {pool})")
    want_rs = arm_rs(arm)
    for side, lines in (("cli", cli), ("srv", srv)):
        stock, brs_e, qcc = cc_echo(lines)
        if want_rs and (not brs_e or stock):
            p.append(f"cc-echo-{side} stock={int(stock)} brs={int(brs_e)} (want burst-robust BBR only)")
        if not want_rs and (not stock or brs_e):
            p.append(f"cc-echo-{side} stock={int(stock)} brs={int(brs_e)} (want quinn's BBR only)")
        if side == "cli":
            if want_rs and qcc == 0:
                p.append(f"no-qcc-block-on-{arm}")
            if want_rs and not any(re.search(r"RWM_BBR_PROBERTT_ROUNDS=1\b", ln) for ln in lines or []):
                p.append("probertt-rounds-not-1")
            if not want_rs and qcc:
                p.append(f"qcc-block-on-{arm}")
    fw = fwdenv(drv)
    if fw is None:
        p.append("no-fwdenv-line")
    else:
        if ("RWM_QUIC_CC=bbr_rs" in fw) != want_rs:
            p.append(f"fwdenv-quic-cc-{'missing' if want_rs else 'present'}")
        if any(x.startswith("RWM_PLACE_T") for x in fw):
            p.append("fwdenv-place-t-present")
        if [x for x in fw if x.startswith("RWM_STORE=")]:
            p.append("fwdenv-store-present (want none)")
        pl = [x for x in fw if x.startswith("RWM_STORE_PATH_POOL=")]
        want_pl = ["RWM_STORE_PATH_POOL=%d" % pool] if pool != SHIPPED_POOL else []
        if pl != want_pl:
            p.append(f"fwdenv-pool={pl} (want {want_pl})")
    if not sha_want or not sha:
        p.append(f"bin-sha-uncheckable (row sha {str(sha)[:12] or None}, seat {str(sha_want)[:12] or None})")
    elif sha != sha_want:
        p.append(f"bin-sha={str(sha)[:12]} (want {sha_want[:12]})")
    return p


LEGDROP_T, LEGDROP_N = 5.0, 20
_NPACT = re.compile(r"\[DIAG\] t=([\d.]+)s .*? np_act=(\d+)")


def legdrop_ticks(cli):
    return sum(1 for ln in cli or [] for m in [_NPACT.search(ln)] if m and float(m.group(1)) > LEGDROP_T and m.group(2) == "1")


def final_status(row, cli):
    """The plan-70 statuses on top of the common ones: a DNF is VOID-DNF, and more than LEGDROP_N client ticks past 5 s with np_act=1 is VOID-LEGDROP. Only a row the common rules left LIVE changes."""
    n = legdrop_ticks(cli)
    row["legdrop_ticks"] = n
    if row.get("status") != "LIVE":
        return
    if row.get("dnf"):
        row["status"] = "VOID-DNF"
        row["problems"].append("dnf")
    elif n > LEGDROP_N:
        row["status"] = "VOID-LEGDROP"
        row["problems"].append(f"legdrop-ticks={n}")


NEVER = ("bin-sha",)      # a wrong binary is never replaced: the harness aborts on it


def replace_kind(r):
    """-> why this ledger row's slot is replaceable, or None."""
    st = r.get("status")
    if st == "LIVE" and not r.get("dnf"):
        return None
    if st == "VOID-ONDISK" or any(str(x).startswith(NEVER) for x in r.get("problems") or []):
        return None
    return {"WITNESS-FAIL": "witness", "VOID-DNF": "dnf", "VOID-LEGDROP": "legdrop", "VOID-COTENANT": "cotenant", "VOID-RC": "rc", "NO_DATA": "no-data"}.get(st, "dnf" if r.get("dnf") else "void:" + str(st))


def _mine(ledger, cell, arm, seed, rep):
    import place38_parse as pp
    rows, _ = pp.rows_of([ledger])
    return [r for r in rows if (r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep"))) == (cell, arm, str(seed), str(rep))]


def replace_reason(ledger, cell, arm, seed, rep):
    mine = _mine(ledger, cell, arm, seed, rep)
    return replace_kind(mine[0]) if len(mine) == 1 else None


def voided(ledger):
    """[(cell, store, arm, seed, rep, reason)] in table order: the slots with exactly one row that is replaceable."""
    import place38_parse as pp
    rows, _ = pp.rows_of([ledger])
    n = {}
    for r in rows:
        k = (r.get("cell"), r.get("arm"), str(r.get("seed")), str(r.get("rep")))
        n[k] = n.get(k, 0) + 1
    out = []
    for c, s, a, sd, rp in table():
        if n.get((c, a, sd, str(rp)), 0) == 1:
            why = replace_reason(ledger, c, a, sd, rp)
            if why:
                out.append((c, s, a, sd, rp, why))
    return out


def truncated(text):
    """-> the completed group count of the `TRUNCATED-70a groups=<n>/6` line, or None when the session ran whole."""
    m = re.search(r"^TRUNCATED-70a groups=(\d+)/", text, re.M)
    return int(m.group(1)) if m else None


def check(name, path):
    import place38_parse as pp
    rows, _ = pp.rows_of([path])
    t = open(path, errors="replace").read()
    slots = {(r["cell"], r["arm"], str(r["seed"]), str(r["rep"])) for r in rows}
    tr = truncated(t)
    full = table() if tr is None else table()[:tr * group_rows()]
    want = {(c, a, sd, str(rp)) for c, _, a, sd, rp in full}
    ok = "LD-BATTERY-DONE" in t and slots == want
    print(f"CHECK{name.upper()} done={'LD-BATTERY-DONE' in t} slots={len(slots & want)}/{len(want)} rows={len(rows)} extra={len(slots - want)} truncated={tr if tr is not None else '-'}")
    return 0 if ok else 1


def main(argv):
    if not argv:
        print(__doc__)
        return 2
    cmd, a = argv[0], argv[1:]
    if cmd == "plan":
        for c, s, ar, sd, rp in plan(a[0], a[1] if len(a) > 1 else None):
            print(f"{c} {s} {ar} {sd} {rp}")
        return 0
    if cmd == "count":
        print(len(plan(a[0], a[1] if len(a) > 1 else None)))
        return 0
    if cmd == "armspec":
        cell, arm = a[0], a[1]
        if not valid_slot(cell, arm):
            print(f"UNKNOWN-ARM {arm} at {cell}")
            return 1
        print(arm_bytes(arm), arm_timeout(arm), arm_hint(arm), *arm_env(arm))
        return 0
    if cmd == "replace":
        why = replace_reason(*a[:5])
        if why:
            print(why)
            return 0
        return 1
    if cmd == "voided":
        for c, s, ar, sd, rp, why in voided(a[0]):
            print(f"{c} {s} {ar} {sd} {rp} {why}")
        return 0
    if cmd == "groupok":
        return 0 if group_ok(int(a[0]), int(a[1])) else 1
    if cmd == "check":
        return check(a[0], a[1])
    if cmd == "grouprows":
        print(group_rows())
        return 0
    if cmd == "budget":
        print(budget(a[0]))
        return 0
    print(f"unknown command {cmd}")
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
