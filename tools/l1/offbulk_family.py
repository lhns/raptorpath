#!/usr/bin/env python3
"""The off-Bulk guard's family scorer (docs/derivations/guard-offbulk.md offbulk-v2, sections 3-5): rank-minp over the fixed clause family, keyed by (stage, cell) pools; one-sided (CAND worse) in the law
variant and two-sided, with coded share, in the identity variant; veto pools at held cells; the TRADE rule; the confirmation run; d80 and the median ratio per clause; the gauge and absolute witnesses;
and the section 4.4 precedence table. The row parser and the batteries are plan_offbulk.py; the lines of guard.txt are offbulk_guard.py.

    score_guard(reg, stages, owed=None, confirm=None, n_perm=10000, flags=None) -> Result

reg (the registration, plan_offbulk.parse_registration): variant law | identity, base_arm, cand_arm (the arm names of the ledger rows), law {token, ran, direction, base_reading} (None for an identity
change without a gauge), trade [(stage, cell, clause, band_hi, source)], readouts {(stage, cell): {"coded_share": up|down|none, "inorder_delay": up|down|none}}, fixes_input (a T-count or a class
"<stage>/<cell>" the change fixes), pins {(stage, cell): "PIN"} from the bind gauges.
stages: {stage letter: the stage's rows, every cell, every arm}. owed: truth_check.load_owed. flags: facts other scorers supply (c_fail, r2_hold, cut, aborted, stops, replaced_over_cap, held_cells: "<stage>/<cell>" classes forced to the veto role).
confirm: None (the confirmation run is pending) | {"p": p} | {"rows": {stage: rows}} (the argmin pool re-scored on a fresh run) | {"abs": {"<stage>/<cell>": bool}} (a single out-of-band T-loss row seen again).
A stage the registration does not list is not scored; E and C are not family pools (R2-HOLD and T1 are `flags`).
Registration options (plan_offbulk.parse_registration; every default is today's behaviour): reg["null"] "mc" | "exact" (the family's permutation null: n_perm draws, or every within-seed labelling);
reg["gauges_in_family"] (the law / identity gauge reading is a clause of each pool where it is read, two-sided in the identity variant, one-sided against the registered direction in the law variant, so it
falls under the confirmation rule; the immediate gauge_moved NOT-IDENTICAL path is then off)."""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import offbulk_b1 as b1  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_gauge as og  # noqa: E402
import plan_offbulk as po  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import offbulk_stats as st  # noqa: E402
import truth_check as tc  # noqa: E402
import uscore as us  # noqa: E402

FORM = "offbulk-v2"
FAMILY_STAGES = ("A", "R", "M", "P", "L", "Q")      # pools in the family; the order fixes the joint RNG stream (Q, the c8 Realtime stage of a registration that lists it, last: absent in every other registration)
PACED_STAGES = ("P", "L")
MIN_LIVE = 10
MAX_REPLACED = 4
P_FAMILY = 0.05
WINDOW_SHARE = 0.90
WINDOW_SEVERE = 0.75          # the windowed fed-vs-truth clause: the share of windows (2 s, >= 200 losses) with fed / truth in [0.8, 1.25] a CAND row must reach
GAUGE_CLAUSE = "law-gauge"
U_FOLDS = ("goodput", "inorder_delay_mean")      # offbulk-v3 (paper 9.1): the two clauses U@delta replaces in the scored pools A, R, M
PRECEDENCE = ("ABS-FAIL", "DEFECT-DIAGNOSE", "FAIL", "HOLD", "NO VERDICT", "NEEDS-MORE", "GUARD-BLIND", "TRADE", "PASS")


class Result:
    def __init__(self):
        self.verdict = None
        self.fired = []            # [(order, label)] every row of 4.4 that fires
        self.stage_cells = {}      # (stage, cell) -> dict
        self.abs_lines = []        # T-loss / T-count / T-complete readings
        self.clauses = []          # GUARD-CLAUSE facts
        self.readouts = []         # GUARD-READOUT facts
        self.binds = []            # GUARD-BIND facts
        self.family = {}
        self.notes = []
        self.members = []          # per-member gauge readings of a batch (6.1)
        self.reported = {}         # a batch's S-1 vs B and S vs S-1 comparisons (reported, never decisive)
        self.attribution = False   # S-1 vs B already fails: the stack minus its last member is the first suspect
        self.blind_members = []
        self.findings = []         # findings that are no verdict by themselves (the sweep-horizon floor), printed as GUARD-FINDING
        self.copa = []             # the Copa cap's share of ticks per stage-cell and arm (GUARD-BIND copa-cap, reported)
        self.member_cells = {}     # batch 2: member name -> cells_acts() (ACTS by its listed cells, no B comparison)
        self.identity = {}         # batch 2: identity member name -> identity_member() (S against its `against` arm, two-sided)


def _stage_cells(reg, stages):
    out = []
    for s in FAMILY_STAGES:
        rows = stages.get(s)
        if not rows:
            continue
        for cell in sorted({r["cell"] for r in rows}):
            out.append((s, cell))
    return out


def _slot(r):
    return (r["cell"], r["arm"], str(r["seed"]), str(r["rep"]))


def _final_rows(rows):
    """The last row of every slot (a replacement supersedes its void), in first-seen order."""
    final = {}
    for r in rows:
        final[_slot(r)] = r
    return list(final.values()), sum(1 for k in {_slot(r) for r in rows} if sum(1 for r in rows if _slot(r) == k) > 1)


def _status(r, law):
    """The row's effective status: a LIVE row whose law gauge did not run is a VOID-INERT row (4.1, symmetric on both arms). `law` is one gauge or, for a batch, the list of every member's gauge."""
    laws = law if isinstance(law, list) else ([law] if law else [])
    for lw in laws:
        if lw.get("arms") and r.get("arm") not in lw["arms"]:      # a gauge the registration says only some arms print (a batch's last member: `on C`): absence on the others is expected
            continue
        if lw.get("stages") and r.get("stage") not in lw["stages"]:      # a condition that holds at named stages only
            continue
        if lw.get("base_reading") and r.get("arm") == "B":      # a registered BASE reading (the law is new): BASE prints no gauge and reads that value by construction (og.law_reads), so its rows are not void for it
            continue
        if lw.get("cells") and (r.get("stage"), r.get("cell")) not in lw["cells"]:      # ... or at named stage-cells only (`ld<i>= field 1 > 0` at A/c8-100, where the quinn buffer evicts)
            continue
        if r.get("status") == "LIVE" and not og.ran(rw.ran_value(r, lw), lw.get("ran", "present")):
            return "VOID-INERT"
    return r.get("status")


def u_clause(stage):
    """The U clause's name at a stage, its price in the name (`U@0.5`): the value reader takes delta from it."""
    return "U@%g" % po.stage_price(stage)


def is_u(clause):
    return clause.startswith("U@")


def u_entry(r):
    """An offbulk row as uscore's (group, g, d): a DNF or crash is g = 0 (the worst group); the group is the row's (seed, rep)."""
    if rw.is_bad(r):
        return ((str(r["seed"]), str(r["rep"])), 0.0, None)
    return ((str(r["seed"]), str(r["rep"])), rw.clause_value(r, "goodput"), rw.clause_value(r, "inorder_delay_mean"))


def _clauses_for(stage, veto, identity, gauge=None, one_sided=(), u_form=False):
    base = rw.PACED_CLAUSES if stage in PACED_STAGES else rw.SCORED_CLAUSES
    sided = "two" if identity else "one"
    out = [(c, rw.WORSE[c], "one" if c in one_sided else sided) for c in base]      # `One-sided clauses:` (the cleanup change): CPU scored candidate-worse inside the two-sided identity family
    if u_form and not veto and not identity and stage not in PACED_STAGES:      # offbulk-v3: U@delta in place of goodput and in-order delay (lower U is worse); veto and paced pools, and the identity variant (a no-change claim: each axis two-sided), keep their clauses
        out = [(u_clause(stage), -1, sided)] + [x for x in out if x[0] not in U_FOLDS]
    if identity and not veto:
        out.append(("coded_share", rw.WORSE["coded_share"], "two"))
    if veto:
        out.append(("T-loss-not-worse", 1, "one"))
    if gauge:
        out.append(gauge)
    return out


def _gauge_clause(reg, identity):
    """The gauge as a family clause (registration option gauges_in_family): two-sided in the identity variant (and when no direction is registered); in the law variant one-sided with the move AGAINST the
    registered direction worse (direction up: lower is worse, sign -1). None when the registration has no gauge or does not ask for it."""
    law = reg.get("law")
    if not reg.get("gauges_in_family") or not law:
        return None
    d = law.get("direction")
    if identity or d not in ("up", "down"):
        return (GAUGE_CLAUSE, 1, "two")
    return (GAUGE_CLAUSE, -1 if d == "up" else 1, "one")


def _value_fn(reg):
    """The clause value reader of a registration's pools: rw.clause_value, plus the gauge clause (the row's gauge reading; a BASE row that prints none reads 0 when the registration names the old law's
    reading, as offbulk_gauge.law_reads does)."""
    law = reg.get("law")
    base_arm = reg.get("base_arm")

    def value(r, clause):
        if is_u(clause):
            return us.u(rw.clause_value(r, "goodput"), rw.clause_value(r, "inorder_delay_mean"), float(clause[2:]))
        if clause != GAUGE_CLAUSE:
            return rw.clause_value(r, clause)
        v = rw.gauge_value(r, law)
        return 0.0 if v is None and law.get("base_reading") and r.get("arm") == base_arm else v
    return value


def trade_inside(ratio, t):
    """Is the CAND/BASE median ratio inside the trade's band? A clause where lower is worse (goodput: rw.WORSE < 0) has a LOWER band (ratio >= band), every other clause an upper one (ratio <= band)."""
    if ratio is None:
        return False
    return ratio >= t[3] if rw.WORSE.get(t[2], 1) < 0 else ratio <= t[3]


def _ratio(base, cand, clause, value=rw.clause_value):
    if is_u(clause):      # a ratio of log utilities means nothing: GUARD-U prints dU
        return None
    b = st.median([value(r, clause) for r in base])
    c = st.median([value(r, clause) for r in cand])
    return None if not b or c is None else c / b


def fspan_(s):
    return "-" if s is None else "%.3f..%.3f" % s


def window_cell(shares):
    """The row quantifier of the windowed clause at its cell (provisional until the S-vs-S calibration): of the n S rows at most ceil(n/12) may read below WINDOW_SHARE (an UNREAD row, share None, counts as below: an
    unreadable row is not a pass), none below WINDOW_SEVERE; more than that but at most twice the allowance and none severe -> HOLD (the confirmation run decides, the same quantifier on its rows); otherwise ABS-FAIL.
    No rows at all is ABS-FAIL. -> dict(verdict IN-BAND | HOLD | ABS-FAIL, n, below, unread, allow, have)."""
    n = len(shares)
    have = [x for x in shares if x is not None]
    below = sum(1 for x in shares if x is None or x < WINDOW_SHARE)
    severe = any(x < WINDOW_SEVERE for x in have)
    allow = -(-n // 12) if n else 0
    if not n or severe or below > 2 * allow:
        v = "ABS-FAIL"
    elif below > allow:
        v = "HOLD"
    else:
        v = "IN-BAND"
    return {"verdict": v, "n": n, "below": below, "unread": n - len(have), "allow": allow, "have": have}


def score_guard(reg, stages, owed=None, confirm=None, n_perm=st.N_PERM, flags=None):
    flags = flags or {}
    owed = owed or {}
    method = reg.get("null") or "mc"
    identity = reg["variant"] == "identity"
    law = reg.get("law")
    members = list(reg.get("members") or [])
    batch = len(members) >= 2
    inert_laws = [] if batch else law      # a batch never voids a row on one member's gauge (a silent member would erase the others' rows): each member reads the rows its own gauge ran on
    ba, ca = reg["base_arm"], reg["cand_arm"]
    res = Result()
    pools, cells = [], {}
    fx_in = reg.get("fixes_input")
    fixes_list = [] if not fx_in else (list(fx_in) if isinstance(fx_in, (list, tuple)) else [fx_in])
    over_cap = bool(flags.get("replaced_over_cap"))
    # ---- per stage-cell: statuses, truth class, role ------------------------------------------------------------------------------------------
    for s, cell in _stage_cells(reg, stages):
        allrows = [r for r in stages[s] if r["cell"] == cell and r["arm"] in (ba, ca)]
        final, n_repl = _final_rows(allrows)
        over_cap = over_cap or n_repl > MAX_REPLACED
        eff = {id(r): _status(r, inert_laws) for r in final}
        inert = [r for r in final if eff[id(r)] == "VOID-INERT"]
        twice = any(sum(1 for q in allrows if _slot(q) == _slot(r) and _status(q, inert_laws) == "VOID-INERT") > 1 for r in inert)
        blind = bool(inert) and (len(inert) > MAX_REPLACED or twice)
        # a BLIND stage keeps its VOID-INERT rows live for the outcome clauses (4.3); otherwise they are voids, not scored
        lv = lambda arm: [r for r in final if r["arm"] == arm and (eff[id(r)] == "LIVE" or (blind and eff[id(r)] == "VOID-INERT"))]       # noqa: E731
        base, cand = lv(ba), lv(ca)
        crash_b, crash_c = rw.crashed(final, ba), rw.crashed(final, ca)
        cls = f"{s}/{cell}"
        truth = tc.classify(base, cand, cls, owed, fixes=cls in fixes_list)
        forced = cls in (flags.get("held_cells") or ())      # a registration's held cells (the stack guard's A c8 and L) veto whatever the truth class reads
        held = truth["verdict"].startswith("HELD") or truth["verdict"] == "UNREAD-LOWCOUNT" or forced
        node = truth.get("node") or (truth["verdict"][5:] if truth["verdict"].startswith("HELD-") else None) or ("REGISTERED-HELD" if forced else None)
        if truth["verdict"] == "UNREAD-LOWCOUNT":
            node = "UNREAD-LOWCOUNT"
        role = "veto" if held else "scored"
        n_cand = len(cand)
        unread_veto = held and n_cand < MIN_LIVE
        cells[(s, cell)] = {"stage": s, "cell": cell, "base": base, "cand": cand, "live_b": len(base), "live_c": n_cand, "truth": truth, "role": role, "held_node": node if held else None,
                            "blind": blind, "n_void_inert": len(inert), "crash": (len(crash_b), len(crash_c)), "law_reads": None, "law_p": None, "unread_veto": unread_veto,
                            "short": (len(base) < MIN_LIVE or n_cand < MIN_LIVE) and not held, "final": final}
    res.stage_cells = cells
    k = sum(1 for c in cells.values() if c["role"] == "scored")
    pins = dict(reg.get("pins") or {})
    pins_m = {}      # {(stage, cell): {member name: True}}: a bound registered `@<member>` pins that member's cell only; an unowned bound pins the cell for everyone (key None)
    owner = reg.get("bound_owner") or {}
    for key, c in cells.items():          # 4.2: the class of every bound of the closure at the stage-cell, from the CAND rows' bind fractions (row["bind"][<gauge>]); no gauge -> BIND-UNREAD
        for bound, gauge in reg.get("bounds") or []:
            g_ = gauge.rstrip("=") if gauge else None
            bx = [(r.get("bindx") or {}).get(g_) for r in c["cand"]] if g_ else []
            if g_ and any("bindx" in r for r in c["cand"]):      # a cumulative bind gauge (rwz=, swp=): delta binds / delta calls per path and the mass (offbulk_b1), combined by cell_bind_class
                cls_ = b1.cell_bind_class(bx)
                pins_it = cls_ == "PIN"
                ent = {"bound": bound, "stage": key[0], "cell": key[1], "class": cls_, "mass": b1.mass_of(bx), "calls": sum((b or {}).get("calls", 0) for b in bx)}
                if g_ == "swp":      # the sweep-horizon floor: its own finding; a member-1 PIN only when the swept mass reaches the registered share of the released (rwz) mass
                    f = b1.swp_finding(bx, [(r.get("bindx") or {}).get("rwz") for r in c["cand"]])
                    pins_it = f["pins_member1"]
                    ent.update(swept=f["swept"], released=f["released"], pin_by_mass=f["pins_member1"])
                    if f["finding"]:
                        res.findings.append({"finding": f["finding"], "bound": bound, "stage": key[0], "cell": key[1], "swept": f["swept"], "released": f["released"], "pins_member1": f["pins_member1"]})
            else:
                cls_ = og.bind_class([(r.get("bind") or {}).get(g_) for r in c["cand"]]) if gauge else "BIND-UNREAD"
                pins_it = cls_ == "PIN"
                ent = {"bound": bound, "stage": key[0], "cell": key[1], "class": cls_}
            res.binds.append(ent)
            if pins_it:
                pins_m.setdefault(key, {})[owner.get(g_) if g_ else None] = True
                if not owner.get(g_):
                    pins[key] = "PIN"
        arm_cc = {}      # the Copa cap's share of ticks per arm: reported, never a class, never a pin
        for r in stages.get(key[0], []):
            if r["cell"] == key[1] and r.get("copa_cap"):
                arm_cc.setdefault(r["arm"], []).append(r["copa_cap"]["frac"])
        for a_, v in sorted(arm_cc.items()):
            res.copa.append({"stage": key[0], "cell": key[1], "arm": a_, "n": len(v), "min": min(v), "median": st.median(v), "max": max(v)})
    # ---- gauge witness per stage-cell -------------------------------------------------------------------------------------------------------------
    for key, c in cells.items():
        pinned = pins.get(key) == "PIN"
        if law:
            g = og.law_reads(c["base"], c["cand"], law, k, held=c["held_node"], blind=c["blind"], pinned=pinned, identity=identity)
            c["law_reads"], c["law_p"] = g["reads"], g["p"]
        else:
            c["law_reads"], c["law_p"] = ("HELD-" + c["held_node"]) if c["held_node"] else "INERT", None
        if batch:      # 6.1: every member has its own witness, S rows against B rows, in the member's registered direction
            def _blind_m(m):      # blindness is the member's own: more VOID-INERT rows than the replacement cap on ITS gauge (and conditions), not another member's
                mlaws = [m["law"]] + [dict(cc, arms=m.get("arms")) for cc in m.get("conds") or []]
                return sum(1 for r in c["final"] if _status(r, mlaws) == "VOID-INERT") > MAX_REPLACED
            def _ran(m, rows):
                mlaws = [m["law"]] + [dict(cc, arms=m.get("arms")) for cc in m.get("conds") or []]
                return [r for r in rows if _status(r, mlaws) != "VOID-INERT"]
            pm = pins_m.get(key, {})      # a bound owned by another member does not pin this member's cell
            c["member_silent"] = {m["name"]: [sum(1 for r in c[a] if r not in _ran(m, c[a])) for a in ("base", "cand")] + [len(c["base"]), len(c["cand"])] for m in members}      # rows the member's gauge did not run on (labelled, not dropped): [base, cand, n base, n cand]
            c["member_reads"] = {m["name"]: og.law_reads(_ran(m, c["base"]), _ran(m, c["cand"]), m["law"], k, held=c["held_node"], blind=_blind_m(m), pinned=pinned or (None in pm) or (m["name"] in pm), identity=identity) for m in members}
    # ---- the family pools -------------------------------------------------------------------------------------------------------------------------
    value = _value_fn(reg)
    gclause = _gauge_clause(reg, identity)
    u_form = reg.get("form") == po.FORM_U
    # ---- GUARD-U (paper 9.1), every non-paced stage-cell, both forms (in offbulk-v2 a report only); the rails decide in offbulk-v3 at the scored pools ----------
    res.u = {}
    for key, c in cells.items():
        b_ = [u_entry(r) for r in c["base"] + rw.crashed(stages[key[0]], ba, key[1])]
        c_ = [u_entry(r) for r in c["cand"] + rw.crashed(stages[key[0]], ca, key[1])]
        r_ = us.score(b_, c_, po.stage_price(key[0])) if key[0] not in PACED_STAGES else {"rails": us.rails(b_, c_, po.stage_price(key[0])), "paced": True}
        r_["role"] = c["role"]
        res.u[key] = r_
    for key, c in cells.items():
        if c["unread_veto"]:
            continue
        gauge = gclause if gclause and c["law_reads"] in ("ACTS", "INERT") else None      # only where the gauge is read (executes on every CAND row and has a BASE comparison)
        cl = _clauses_for(key[0], c["role"] == "veto", identity, gauge, reg.get("one_sided") or (), u_form=u_form)
        base = c["base"] + rw.crashed(stages[key[0]], ba, key[1])
        cand = c["cand"] + rw.crashed(stages[key[0]], ca, key[1])
        c["pool_clauses"] = cl
        for t in reg.get("trade") or []:      # offbulk-v3: a trade on a clause this pool folded into U@delta has nothing to buy; its single-axis bound is the rail (a veto pool keeps the clause, and the trade)
            if (t[0], t[1]) == key and t[2] in U_FOLDS and not any(n == t[2] for n, _, _ in cl):
                raise ValueError("trade %s/%s/%s: offbulk-v3 folds that clause into U@delta at a scored pool; its single-axis bound is the rail (paper 9.1)" % t[:3])
        pools.append(st.Pool(key, base, cand, cl, value, rw.is_bad))
    trade = list(reg.get("trade") or [])
    fam = st.rank_minp(pools, n_perm, method=method) if pools else {"p": 1.0, "T_true": 1.0, "p_true": {}, "argmin": None, "n_perm": n_perm, "n_clauses": 0, "method": method}
    for (key, name), p in sorted(fam["p_true"].items()):
        c = cells[key]
        sided = next(sd for n, _, sd in c["pool_clauses"] if n == name)
        sign = next(sg for n, sg, _ in c["pool_clauses"] if n == name)
        res.clauses.append({"stage": key[0], "cell": key[1], "clause": name, "p": p, "sided": sided, "d80": st.d80(c["base"], name, value, sign) if name not in ("T-loss-not-worse", GAUGE_CLAUSE) and not is_u(name) else None,
                            "ratio": _ratio(c["base"], c["cand"], name, value)})
    # ---- trade (3.4): the family minus the trade clauses reads p > 0.05 and every trade clause's CAND/BASE median is inside its band ---------------
    tradeset = {(t[0], t[1], t[2]) for t in trade}
    trade_ok = False
    if trade and fam["p"] <= P_FAMILY:
        minus = [st.Pool(p.key, p.rows[:p.nb], p.rows[p.nb:], [x for x in p.clauses if (p.key[0], p.key[1], x[0]) not in tradeset], value, rw.is_bad) for p in pools]
        rest = st.rank_minp([p for p in minus if p.clauses], n_perm, method=method)
        inside = all(trade_inside(_ratio(cells[(t[0], t[1])]["base"], cells[(t[0], t[1])]["cand"], t[2]), t) for t in trade if (t[0], t[1]) in cells)
        trade_ok = rest["p"] > P_FAMILY and inside
        fam["p_minus_trade"] = rest["p"]
    arg = fam["argmin"]
    fam["argmin_label"] = None if arg is None else f"{arg[0][0]}/{arg[0][1]}/{arg[1]}"
    # ---- the confirmation run (3.3) ----------------------------------------------------------------------------------------------------------------
    confirm_state = "none"
    if fam["p"] <= P_FAMILY and not trade_ok:
        confirm_state = "pending"
        if confirm and "p" in confirm:
            confirm_state = confirm["p"]
        elif confirm and "rows" in confirm and arg:
            confirm_state = _confirm_rows(reg, confirm["rows"], arg[0], cells, identity, law, n_perm, method)
    fam["confirm"] = confirm_state
    # ---- offbulk-v3: the U class routes a family failure carried by U@delta (paper 9.1): TRADE loses|ties or LOSES-PARTIAL -> HOLD-LADDER, its pre-registered exit; every other class the
    # confirmation run as before ------------------------------------------------------------------------------------------------------------------------
    ladder = None
    if u_form and fam["p"] <= P_FAMILY and not trade_ok and arg and is_u(arg[1]):
        uc = res.u.get(arg[0]) or {}
        if (uc.get("class") == "TRADE" and uc.get("reads") in ("loses", "ties")) or uc.get("class") == "LOSES-PARTIAL":
            lad = (confirm or {}).get("ladder")
            ladder = "pending" if not lad else ("cleared" if lad["p"] > P_FAMILY else ("trade" if lad["dprime_p"] > P_FAMILY and lad.get("rails") else "fail"))
            fam["ladder"] = dict(lad or {}, state=ladder)
    fam["ladder_state"] = ladder
    rails_broken = [f"{k_[0]}/{k_[1]}:{'+'.join(v['rails']['broken'])}" for k_, v in sorted(res.u.items()) if v["role"] == "scored" and v["rails"]["broken"]] if u_form else []
    fam["rails_broken"] = rails_broken
    fam["trade"] = "none" if not trade_ok else ",".join("%s/%s/%s" % (t[0], t[1], t[2]) for t in trade)
    fam["trade_ok"] = trade_ok
    fam["trade_names"] = [t[5] for t in trade if len(t) > 5 and t[5]] if trade_ok else []      # a trade's owner-given name (printed beside a TRADE label)
    fam["trade_out"] = [(t, r) for t in trade if (t[0], t[1]) in cells and not trade_inside(r := _ratio(cells[(t[0], t[1])]["base"], cells[(t[0], t[1])]["cand"], t[2]), t)]      # trade clauses outside their band
    res.family = fam
    # ---- absolute clauses (5) -------------------------------------------------------------------------------------------------------------------
    abs_fail, abs_hold = [], []
    for key, c in cells.items():
        t = c["truth"]
        v = t["verdict"]
        res.abs_lines.append({"clause": "T-loss", "stage": key[0], "cell": key[1], "base": t["base"], "cand": t["cand"], "band": tc.BAND, "verdict": v, "n_out_cand": t["n_out_cand"]})
        if v == "ABS-FAIL":
            seen = ((confirm or {}).get("abs") or {}).get(f"{key[0]}/{key[1]}")
            if t["n_out_cand"] >= 2 or seen is True:
                abs_fail.append(f"T-loss {key[0]}/{key[1]}")
            elif seen is False:
                res.notes.append(f"T-loss {key[0]}/{key[1]}: one CAND row out of band, not seen again in the confirmation run: reported, clears")
            else:
                abs_hold.append(f"T-loss {key[0]}/{key[1]}")
        if key[0] in ("R", "M", "E", "Q"):          # T-complete: every CAND row completes wherever every BASE row does
            bd = [r for r in stages[key[0]] if r["cell"] == key[1] and r["arm"] == ba]
            cd = [r for r in stages[key[0]] if r["cell"] == key[1] and r["arm"] == ca and r.get("status") in ("LIVE", "VOID-RC", "NO_DATA")]
            if bd and not any(rw.is_bad(r) for r in bd) and any(rw.is_bad(r) for r in cd):
                res.abs_lines.append({"clause": "T-complete", "stage": key[0], "cell": key[1], "base": None, "cand": None, "band": None, "verdict": "ABS-FAIL"})
                abs_fail.append(f"T-complete {key[0]}/{key[1]}")
        if "T-window" in fixes_list and key == ("A", po.WIRE_CELL):      # the windowed fed-vs-truth clause (offbulk_windows) at A c8 leg 0, over the S rows (quantifier: window_cell)
            wc = window_cell([r.get("twin_share") for r in c["cand"]])
            seen = ((confirm or {}).get("abs") or {}).get(f"T-window {key[0]}/{key[1]}")
            v_ = wc["verdict"]
            if v_ == "HOLD":
                v_ = "ABS-FAIL" if seen is True else ("IN-BAND" if seen is False else "HOLD-CONFIRM")
            res.abs_lines.append({"clause": "T-window", "stage": key[0], "cell": key[1], "base": None, "cand": (min(wc["have"]), max(wc["have"])) if wc["have"] else None, "band": (WINDOW_SHARE, 1.0), "verdict": v_,
                                  "detail": "rows=%d below=%d unread=%d allow=%d" % (wc["n"], wc["below"], wc["unread"], wc["allow"])})
            if v_ == "ABS-FAIL":
                abs_fail.append(f"T-window {key[0]}/{key[1]}")
            elif v_ == "HOLD-CONFIRM":
                abs_hold.append(f"T-window {key[0]}/{key[1]}")
            elif wc["verdict"] == "HOLD":
                res.notes.append(f"T-window {key[0]}/{key[1]}: {wc['below']} of {wc['n']} rows below {WINDOW_SHARE}, not seen again in the confirmation run: reported, clears")
        if "T-count" in fixes_list and key[0] in ("A", "M", "R", "P") and key[1].startswith("c2"):
            # T-count is REPORTED, never banded (no band registered yet): infl / sout on flat pairs (count > 100 at both ticks), the same quantity on every arm. A row with no flat pair is UNREAD
            # (counted in the detail, never a pass); the cell reads UNREAD below MIN_READ_ROWS read rows on an arm. No verdict is drawn from it.
            def _tc(rows):
                v = [r.get("tcount_ratio") for r in rows]
                have_ = [x for x in v if x is not None]
                return (min(have_), max(have_)) if have_ else None, len(have_), len(v)
            tb, nb_, nbt = _tc(c["base"])
            tm_, nm_, nmt = _tc([r for r in stages[key[0]] if r["cell"] == key[1] and r["arm"] == "P" and r.get("status") == "LIVE"]) if "P" != ba and "P" != ca else (None, 0, 0)
            tcnd, nc_, nct = _tc(c["cand"])
            res.abs_lines.append({"clause": "T-count", "stage": key[0], "cell": key[1], "base": tb, "cand": tcnd, "band": None,
                                  "verdict": "REPORTED" if min(nb_, nc_) >= b1.MIN_READ_ROWS else "UNREAD",
                                  "detail": "read=%d/%d+%d/%d%s" % (nc_, nct, nb_, nbt, (" s1=%s read=%d/%d" % (fspan_(tm_), nm_, nmt)) if nmt else "")})
    abs_fail += list(flags.get("abs_fails") or [])
    cut_or_aborted = bool(flags.get("aborted") or flags.get("cut"))      # a stage that never ran, or was cut, is UNSCOREABLE / TRUNCATED, not an absent-cell ABS-FAIL
    if "T-window" in fixes_list and "A" in stages and not cut_or_aborted and ("A", po.WIRE_CELL) not in cells:      # a clause the change fixes whose cell has no rows is no pass: the witness is absent
        res.abs_lines.append({"clause": "T-window", "stage": "A", "cell": po.WIRE_CELL, "base": None, "cand": None, "band": (WINDOW_SHARE, 1.0), "verdict": "ABS-FAIL", "detail": "rows=0 (the cell has no rows)"})
        abs_fail.append(f"T-window A/{po.WIRE_CELL} (no rows)")
    # ---- IFD-ID (E15, exact): infl_i - ifd_i == m_rwz,i - m_swp,i on every post-boot tick and path of the arms that print ifd= (S-1 and S). ONE violating tick is a DEFECT-DIAGNOSE (a charge or release
    # bypassed the ledger: diagnose, no confirmation run, no HOLD-CONFIRM); a cell with fewer than MIN_READ_ROWS read rows on an arm is UNREAD, never a pass.
    defects, ifd_unread = [], []
    if "IFD-ID" in fixes_list and not flags.get("_reported"):
        for key in sorted(cells):
            for arm_ in sorted(a_ for a_ in {r["arm"] for r in stages[key[0]] if r["cell"] == key[1]} - {ba} if po.prints_ifd(reg, a_)):      # the arms that print ifd= (S-1, S): B0 and K run the BASE and KCPU builds
                rows_ = _final_rows([r for r in stages[key[0]] if r["cell"] == key[1] and r["arm"] == arm_])[0]
                live_ = [r for r in rows_ if r.get("status") == "LIVE"]
                read = [r for r in live_ if r.get("ifd_id") and not r["ifd_id"]["unread"]]
                bad_ = [r for r in read if r["ifd_id"]["violations"] > 0]
                if bad_:
                    f_ = bad_[0]["ifd_id"]["first"]
                    v_, why = "DEFECT-DIAGNOSE", "rows=%d violating ticks=%d first t=%s path=%s lhs=%s rhs=%s" % (len(bad_), sum(r["ifd_id"]["violations"] for r in bad_), f_[0], f_[1], f_[2], f_[3])
                    defects.append(f"IFD-ID {key[0]}/{key[1]} arm {arm_}")
                elif len(read) < b1.MIN_READ_ROWS:
                    v_, why = "UNREAD", "read rows %d of %d live (< %d)%s" % (len(read), len(live_), b1.MIN_READ_ROWS, "; " + next((r["ifd_id"]["why"] for r in live_ if r.get("ifd_id") and r["ifd_id"]["unread"]), ""))
                    ifd_unread.append(f"{key[0]}/{key[1]} arm {arm_}")
                else:
                    v_, why = "EXACT", "rows=%d ticks=%d excluded=%d" % (len(read), sum(r["ifd_id"]["scored"] for r in read), sum(r["ifd_id"]["excluded"] for r in read))
                res.abs_lines.append({"clause": "IFD-ID", "stage": key[0], "cell": key[1], "base": None, "cand": None, "band": None, "verdict": v_, "detail": "arm=%s %s" % (arm_, why)})
    # ---- DEAD-CLOSE (rec-liveness-oneway-gap, exact): the candidate's rows print no DEAD close at either end ([RJ] dead_tx / dead_rx); a stage that never has an acceptor death must read 0. The sum runs over EVERY
    # candidate row that has logs, a void or replaced row included (a false acceptor death on a row that was then replaced still happened). ONE row with a DEAD close is a false acceptor death: DEFECT-DIAGNOSE
    # (diagnose, no confirmation run). A slot whose final candidate row has no log (None) is UNREAD, never a zero. The candidate's leg-death counter is reported beside it (`deaths`).
    if "dead-close" in (reg.get("witnesses") or ()) and not flags.get("_reported"):
        for key in sorted(cells):
            all_ = [r for r in stages[key[0]] if r["cell"] == key[1] and r["arm"] != ba]
            read_ = [r for r in all_ if isinstance(r.get("dead_closes"), dict)]
            bad_ = [r for r in read_ if r["dead_closes"]["total"] > 0]
            final_ = _final_rows(all_)[0]
            nolog_ = [r for r in final_ if not isinstance(r.get("dead_closes"), dict)]
            deaths_ = sum(r["dead_closes"].get("deaths", 0) for r in read_)
            if bad_:
                v_, why = "DEFECT-DIAGNOSE", "rows=%d of %d read dead_tx=%d dead_rx=%d deaths=%d (first seed %s rep %s)" % (len(bad_), len(read_), sum(r["dead_closes"]["tx"] for r in bad_), sum(r["dead_closes"]["rx"] for r in bad_), deaths_, bad_[0].get("seed"), bad_[0].get("rep"))
                defects.append(f"DEAD-CLOSE {key[0]}/{key[1]}")
            elif nolog_ or not read_:
                v_, why = "UNREAD", "%d final candidate rows without a log, %d rows read, deaths=%d" % (len(nolog_), len(read_), deaths_)
                ifd_unread.append(f"DEAD-CLOSE {key[0]}/{key[1]}")
            else:
                v_, why = "ZERO", "rows=%d (void and replaced included) dead_tx=0 dead_rx=0 deaths=%d" % (len(read_), deaths_)
            res.abs_lines.append({"clause": "DEAD-CLOSE", "stage": key[0], "cell": key[1], "base": None, "cand": None, "band": None, "verdict": v_, "detail": why})
    if fam["p"] <= P_FAMILY and not trade_ok and arg and arg[1] == "T-loss-not-worse" and _confirmed(confirm_state):
        abs_fail.append(f"family argmin T-loss-not-worse {fam['argmin_label']}")
    # ---- decision readouts (3.2): coded share and in-order delay, two-sided exact at 0.05 / k over the scored pools ----------------------------------
    unpredicted = []
    for key, c in cells.items():
        if c["role"] != "scored" or c["short"] and not (c["base"] and c["cand"]):
            continue
        pred = (reg.get("readouts") or {}).get(key) or (reg.get("readouts") or {}).get(f"{key[0]}/{key[1]}") or {}
        for name, clause in (("coded_share", "coded_share"), ("inorder_delay", "inorder_delay_mean")) + ((("goodput", "goodput"),) if u_form else ()):
            bv = [value(r, clause) for r in c["base"]]
            cv = [value(r, clause) for r in c["cand"]]
            bv, cv = [x for x in bv if x is not None], [x for x in cv if x is not None]
            if not bv or not cv:
                continue
            p2 = st.exact_rank_sum_p(bv, cv, two_sided=True)
            mb, mc = st.median(bv), st.median(cv)
            moved = p2 <= P_FAMILY / max(k, 1)
            direction = "none" if not moved else ("up" if mc > mb else "down")
            want = pred.get(name, "none")
            verdict = "ok" if identity or not moved or direction == want else "HOLD-UNPREDICTED"
            if verdict != "ok":
                unpredicted.append(f"{name} {key[0]}/{key[1]}")
            res.readouts.append({"name": name, "stage": key[0], "cell": key[1], "p2": p2, "predicted": want, "moved": direction, "verdict": verdict})
    # ---- identity: a moved gauge is NOT-IDENTICAL; law variant: ACTS count and the held-cell move ---------------------------------------------------
    gauge_moved = [] if reg.get("gauges_in_family") else [f"{k_[0]}/{k_[1]}" for k_, c in cells.items() if identity and law and c["law_p"] is not None and c["law_p"] <= og.P_ACTS / max(k, 1)]      # gauges_in_family: the gauge is a family clause, under the confirmation rule
    acts = [k_ for k_, c in cells.items() if c["law_reads"] == "ACTS" and c["role"] == "scored" and (not (law or {}).get("cells") or k_ in [tuple(x) for x in law["cells"]])]      # a single change's `ACTS cells`: the other cells' readings are printed, never the witness
    held_moved = False
    if law and not identity:
        for key, c in cells.items():
            if c["held_node"] and c["base"] and c["cand"]:
                g = og.law_reads(c["base"], c["cand"], law, k)
                held_moved = held_moved or (g["p"] is not None and g["p"] <= og.P_ACTS / max(k, 1))
                c["held_p"] = g["p"]
    short = [f"{k_[0]}/{k_[1]}" for k_, c in cells.items() if c["short"]]
    if batch and not identity:      # batch 2 (draft 3): a switch member's ACTS is its counter's field 1 > 0 on every live S row at at least one LISTED cell (no B comparison); the span-bound member is an identity member, read S against S-1
        for m in members:
            if m.get("cells") is not None:
                res.member_cells[m["name"]] = b2.cells_acts(m, stages, ca)
            if m.get("identity"):
                res.identity[m["name"]] = b2.identity_member(m, stages, cand_arm=ca)
    # ---- the precedence table (4.4) -------------------------------------------------------------------------------------------------------------
    fired = []
    if abs_fail:
        fired.append((1, "ABS-FAIL", "; ".join(abs_fail)))
    if defects:
        fired.append((1, "DEFECT-DIAGNOSE", "; ".join(defects)))
    if ifd_unread and not flags.get("aborted") and not flags.get("cut"):      # an unread exact clause is no pass (a cut or aborted stage is UNSCOREABLE / TRUNCATED below)
        fired.append((4, "NO VERDICT", "exact clause unread at " + "; ".join(ifd_unread)))
    fam_fail = (fam["p"] <= P_FAMILY and not trade_ok and _confirmed(confirm_state)) if ladder is None else ladder == "fail"
    fail_name = "NOT-IDENTICAL" if identity else "FAIL"
    if fam_fail or flags.get("c_fail") or gauge_moved:
        fired.append((2, fail_name, "family p=%.4f argmin %s confirm=%s" % (fam["p"], fam["argmin_label"], confirm_state) if fam_fail else ("C fails at a preset" if flags.get("c_fail") else "gauge moved " + ",".join(gauge_moved))))
    for nm_, im_ in sorted(res.identity.items()):
        if im_["verdict"] == "M7-NOT-IDENTICAL":
            fired.append((2, "M7-NOT-IDENTICAL", f"{nm_}: S against {im_['against']} moved at " + ",".join(im_["moved"])))
    holds = []
    if fam["p"] <= P_FAMILY and not trade_ok and confirm_state == "pending" and ladder is None:
        holds.append("HOLD-CONFIRM")
    if ladder == "pending":
        holds.append("HOLD-LADDER")
    if abs_hold:
        holds.append("HOLD-CONFIRM")
    if unpredicted and not identity:
        holds.append("HOLD-UNPREDICTED")
    if flags.get("r2_hold"):
        holds.append("HOLD-R2")
    holds += list(flags.get("holds") or [])
    if holds:
        fired.append((3, sorted(set(holds))[0] if len(set(holds)) == 1 else "+".join(sorted(set(holds))), "; ".join(sorted(set(holds)))))
    if flags.get("stops"):      # fs_over > 0 on a gate-on row (the gate leaked its bound): a label, PASS / IDENTICAL is withheld; a FAIL or ABS-FAIL above it stands
        fired.append((4, "NO VERDICT", "STOP: fs_over > 0 on stage(s) " + str(flags["stops"]) + " (PASS withheld)"))
    if flags.get("aborted"):
        fired.append((4, "UNSCOREABLE", "abort token " + str(flags["aborted"])))
    elif flags.get("c_cells_mismatch"):
        fired.append((4, "UNSCOREABLE", "stage C cells: " + str(flags["c_cells_mismatch"])))
    elif flags.get("missing_stages"):
        fired.append((4, "UNSCOREABLE", "required stage(s) with no rows: " + str(flags["missing_stages"])))
    elif over_cap:
        fired.append((4, "NO VERDICT", "replacement cap exceeded"))
    elif flags.get("cut"):
        fired.append((4, "TRUNCATED", "a stage was cut"))
    elif short:
        fired.append((4, "UNSCOREABLE", "fewer than %d live rows per arm in scored pool(s) %s" % (MIN_LIVE, ",".join(short))))
    blind_members = []
    if batch and not identity:
        blind_members = [m["name"] for m in members if not m.get("identity") and (res.member_cells[m["name"]]["blind"] if m["name"] in res.member_cells
                                                                                  else not any(c["member_reads"][m["name"]]["reads"] == "ACTS" and c["role"] == "scored" for c in cells.values()))]
        res.members = [{"name": m["name"], "direction": m["law"]["direction"], "token": m["law"]["token"],
                        "reads": ({k_: (v_, None) for k_, v_ in res.member_cells[m["name"]]["reads"].items()} if m["name"] in res.member_cells else
                                  {f"{k_[0]}/{k_[1]}": (c["member_reads"][m["name"]]["reads"], c["member_reads"][m["name"]]["p"]) for k_, c in cells.items()}),
                        "acts": (res.member_cells[m["name"]]["acts"] if m["name"] in res.member_cells else [f"{k_[0]}/{k_[1]}" for k_, c in cells.items() if c["member_reads"][m["name"]]["reads"] == "ACTS" and c["role"] == "scored"]),
                        "identity": bool(m.get("identity")), "cells_rule": m["name"] in res.member_cells,
                        "silent": {f"{k_[0]}/{k_[1]}": c["member_silent"][m["name"]] for k_, c in cells.items() if c["member_silent"][m["name"]][0] or c["member_silent"][m["name"]][1]}} for m in members]
    if batch and not identity and blind_members:
        fired.append((6, "GUARD-BLIND", "member(s) with no ACTS stage-cell: " + ",".join(blind_members)))
    elif law and not batch and not identity and not acts:
        if held_moved:
            nodes = sorted({c["held_node"] for c in cells.values() if c["held_node"]})
            fired.append((5, "NEEDS-MORE-" + (nodes[0] if nodes else "?"), "the law gauge moved only at a held cell"))
        else:
            fired.append((6, "GUARD-BLIND", "no ACTS stage-cell"))
    if ladder == "trade":
        fired.append((7, "TRADE", "HOLD-LADDER exit: the stage's point reproduced, CAND at delta'=%s reads U p=%.4f with the rails kept (the curve is no worse, the point is wrong)" % (fam["ladder"].get("dprime", "-"), fam["ladder"]["dprime_p"])))
    if rails_broken:
        fired.append((7, "TRADE", "rail broken (paper 9.1: goodput >= %.2f, delay <= d_max(delta) against BASE): %s" % (us.F_G, ", ".join(rails_broken))))
    if trade_ok:
        fired.append((7, "TRADE", "family minus trade p=%.4f; trade " % fam.get("p_minus_trade", 1.0) + fam["trade"] + ("".join(" (%s)" % n for n in fam["trade_names"]))))
    if not fired:
        cleared = (fam["p"] <= P_FAMILY and _confirmed(confirm_state) is False) or ladder == "cleared"
        fired.append((8, "IDENTICAL" if identity else ("PASS-AFTER-CONFIRMATION" if cleared else "PASS"), ""))
    fired.sort(key=lambda x: x[0])
    res.fired = [(o, lab) for o, lab, _ in fired]
    res.fired_detail = fired
    res.verdict = fired[0][1]
    res.acts = acts
    res.blind_members = blind_members
    res.k = k
    # ---- the reported comparisons of a batch (6.1): S-1 against B and S against S-1, the same statistic, never decisive ------------------------------------
    res.reported = {}
    if batch and not flags.get("_reported") and po.has_mid(reg):
        for label, b_arm, c_arm in (("S-1 vs B", "B", "P"), ("S vs S-1", "P", "C")):
            present = members[:-1] if c_arm == "P" else members      # S-1 holds every member but the last: the absolute clauses a member fixes are read only where that member is in the stack
            fx = [f for m in present for f in (m.get("fixes") or [])]
            sub_reg = dict(reg, base_arm=b_arm, cand_arm=c_arm, members=[], law=None, trade=[], fixes_input=fx or None)
            r2 = score_guard(sub_reg, stages, owed=owed, confirm=confirm, n_perm=n_perm, flags=dict(flags, _reported=True))
            res.reported[label] = {"verdict": r2.verdict, "p": r2.family["p"], "argmin": r2.family.get("argmin_label"), "clauses": r2.family["n_clauses"]}
        s1 = res.reported["S-1 vs B"]
        res.attribution = s1["p"] <= P_FAMILY or s1["verdict"] in ("ABS-FAIL", "FAIL", "HOLD-CONFIRM")
        if res.attribution:
            res.notes.append(f"S-1 against B already reads {s1['verdict']} (family p {s1['p']:.4f}, argmin {s1['argmin']}): the stack minus its last member is the first suspect, attribute before the last member")
    res.over_cap = over_cap
    return res


def _confirmed(state):
    """True when the confirmation run reproduces the family p <= 0.05; False when it clears; None while pending (or none)."""
    if state in ("none", "pending"):
        return None
    return state <= P_FAMILY


def _confirm_rows(reg, conf_rows, key, cells, identity, law, n_perm, method="mc"):
    """The argmin pool alone, re-scored on a fresh run (12 + 12, seeds 43 and 8) with the same statistic; -> its p."""
    rows = [r for r in conf_rows.get(key[0], []) if r["cell"] == key[1]]
    ba, ca = reg["base_arm"], reg["cand_arm"]
    base, cand = rw.live(rows, ba), rw.live(rows, ca)
    p = st.Pool(key, base + rw.crashed(rows, ba), cand + rw.crashed(rows, ca), cells[key]["pool_clauses"], _value_fn(reg), rw.is_bad)
    return st.rank_minp([p], n_perm, method=method)["p"]
