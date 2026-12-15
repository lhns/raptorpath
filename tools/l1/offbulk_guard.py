#!/usr/bin/env python3
"""The off-Bulk guard file (docs/derivations/guard-offbulk.md section 8): `docs/l1-raw/<plan>/guard.txt`, the lines gate 4 greps, written by the scorer from the committed run directory and re-scored in CI
byte for byte. This module formats them (guard_lines, deterministic: UTF-8, LF, fixed float formats, a fixed line order), computes the engine_tree digest, and drives the family scorer from a registration.

    offbulk_guard.py score <registration.md> <stage>=<ledger> [<stage>=<ledger> ...] [--ledger law-ledger.yaml] [--g <g-stage.json>] [--confirm-p P] [--confirm-c-p P] [--ladder p,dprime,dprime_p,yes|no] [--flag <k>=<v>] [--out guard.txt | --check guard.txt]
  a stage may name several ledgers: A=ld.log,repl.log. Stage C (CAND-only nudges, offbulk_c) feeds the c_fail flag: a preset FAIL (p <= 0.05/3) is HOLD-CONFIRM until --confirm-c-p, then FAIL if that p is <= 0.05.
    offbulk_guard.py engine-tree [<rev>] [--repo <dir>]       the engine_tree digest of a git rev (default HEAD)

engine_tree recipe (one place): the text `<path> <sha>\\n` for the six paths in this order -- raptorpath/, raptorpath-math/, raptorpath-core/, gf256/, Cargo.lock, Cargo.toml -- where <sha> is the
git object sha of the path at the rev (a tree for a directory, a blob for a file; `git rev-parse <rev>:<path>`) and `-` for a path the rev lacks; the digest is the sha256 hex of that text in UTF-8.
`engine_tree_of` is a pure function over the path -> sha map; `git_shas` is the thin git wrapper (the git archive has no .git, so the CI re-score takes the map from the committed guard.txt)."""
import glob
import hashlib
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import guard_stages as gs  # noqa: E402
import offbulk_b2 as b2  # noqa: E402
import offbulk_family as fam  # noqa: E402
import offbulk_rows as rw  # noqa: E402
import plan_offbulk as po  # noqa: E402
import truth_check as tc  # noqa: E402
import uscore as us  # noqa: E402

ENGINE_PATHS = ("raptorpath/", "raptorpath-math/", "raptorpath-core/", "gf256/", "Cargo.lock", "Cargo.toml")


def engine_tree_of(shas):
    """The digest over a {path: sha or None} map (see the module doc for the recipe)."""
    text = "".join(f"{p} {shas.get(p) or '-'}\n" for p in ENGINE_PATHS)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git_shas(rev="HEAD", repo="."):
    out = {}
    for p in ENGINE_PATHS:
        r = subprocess.run(["git", "rev-parse", "--verify", "-q", f"{rev}:{p.rstrip('/')}"], cwd=repo, capture_output=True, text=True)
        out[p] = r.stdout.strip() if r.returncode == 0 else None
    return out


def fp(x, nd=4):
    return "-" if x is None else f"{x:.{nd}f}"


def fspan(s):
    return "-" if s is None or s[0] is None else "%.3f..%.3f" % (s[0], s[1])


def _bin_sha(rows, arm):
    s = {r.get("bin_sha") for r in rows if r["arm"] == arm and r.get("bin_sha")}
    if len(s) > 1:
        raise ValueError(f"arm {arm}: rows carry {len(s)} different bin_sha values")
    return next(iter(s), None)


def _base_repair(rows):
    """ok when every BASE row sent repair (cod > 0, rr > 0 where the row reads one) and, where read, used it (fill_coded > 0)."""
    for r in rows:
        w = r.get("w69") or r.get("w67") or {}
        cod = w.get("cod") if w.get("cod") is not None else r.get("cod")
        rr = w.get("rr") if w.get("rr") is not None else w.get("rr_med")
        if not (cod or 0) > 0 or (rr is not None and not rr > 0) or (w.get("fill_coded") is not None and not w["fill_coded"] > 0):
            return "fail"
    return "ok"


def b2_lines(reg, res, stages):
    """Batch 2's lines (draft 3, 6, 7), all after the family's: a blind switch member (`GUARD-BLIND-<member>`), the identity member's reading (M7) and its `reorder_refused` findings, the T-send witness count, stage E on plain
    rows (E report, T-complete, R2 pairs), the TF / TH / D reports and the B0 identity variant at A c2 and E. Reported readings never enter the family."""
    L = []
    for m in res.members:
        if m.get("identity"):
            continue
        if res.member_cells.get(m["name"], {}).get("blind"):
            cells_ = next((x.get("cells") for x in reg["members"] if x["name"] == m["name"]), None)
            L.append("GUARD-BLIND-%s %s" % (m["name"], "cells=none (blind by construction: no cell is predicted to act; no row is voided)" if not cells_ else "no listed cell reads field 1 > 0 on every live S row: %s" % ",".join("%s:%s" % kv for kv in sorted(m["reads"].items()) if isinstance(kv[1], tuple) or True)))
    for nm, im in sorted(res.identity.items()):
        L.append("GUARD-IDENTITY %s verdict=%s against=%s threshold=%s moved=%s reads=%d" % (nm, im["verdict"], im["against"], fp(im["threshold"], 5), ",".join(im["moved"]) or "none", len(im["reads"])))
        for pool, clause, p in im["reads"]:
            L.append("GUARD-IDENTITY-READ %s %s %s p2=%s" % (nm, pool, clause, fp(p, 5)))
        for r_ in im["refused"]:
            L.append("GUARD-FINDING reorder_refused>0 stage=%s cell=%s seed=%s rep=%s n=%s (the bound bound on the VM: read with this row)" % r_)
    if stages.get("E"):
        L += b2.e_report(stages["E"])["lines"]
    kw = b2.m6_kwargs(reg)
    if kw is not None and stages.get(kw.get("cell", b2.M6_CELL)[0]):
        L += b2.m6_bands(stages, **kw)["lines"]
    for s_, f in (("TF", b2.tf_report), ("TH", b2.th_report), ("D", b2.d_report), ("BL", b2.bl_report)):      # BL (the BL machine at R's cell, untangle identity): reported, never in the family or the verdict
        if stages.get(s_):
            L += f(stages[s_])
    for s_, c_ in (("A", "c2-100"), ("E", "c2-100")):
        if any(r["arm"] == "B0" and r.get("stage") == s_ and r.get("cell") == c_ for r in stages.get(s_, [])):
            L += b2.b0_identity_report(stages[s_], s_, c_)
    return L


def guard_lines(reg, res, stages, registration_ref="-", g_stage=None, stages_line=None, calibration=None, n_per_arm=po.N_GROUPS, aa=False, partial=False, r2=None):
    """The guard.txt lines (a list, no newlines) for a scored guard. `registration_ref` = `<docs path>@<commit>`; `g_stage` = the Bulk 41d stage's {"live": "<n>/<N>", "verdict", "p"}; `stages_line` = guard_stages'
    GUARD-STAGES line; `calibration` = the path of the two-seat session's record, else OWED."""
    ba, ca = reg["base_arm"], reg["cand_arm"]
    allrows = [r for rows in stages.values() for r in rows]
    L = [f"GUARD-FORM {reg.get('form') or po.FORM} variant={reg['variant']} registration={registration_ref}"]
    if aa:      # the A/A (S-vs-S) calibration: every seat one commit and one binary; the expected verdict is IDENTICAL, and the per-arm readings of the windowed clause are the false-fail rate the registration needs before its thresholds are fixed
        L.append("GUARD-AA seats=equal expect=IDENTICAL")
        for arm in sorted({r["arm"] for r in allrows if r.get("stage") == "A" and r.get("cell") == po.WIRE_CELL}):
            arows = [r for r in allrows if r["arm"] == arm and r.get("stage") == "A" and r.get("cell") == po.WIRE_CELL]
            sh = [r.get("twin_share") for r in arows]
            have = [x for x in sh if x is not None]
            L.append("GUARD-CALIB T-window cell=A/%s arm=%s rows=%d unread=%d below=%d min=%s shares=%s" % (po.WIRE_CELL, arm, len(sh), len(sh) - len(have), sum(1 for x in sh if x is None or x < fam.WINDOW_SHARE),
                                                                                                          fp(min(have)) if have else "-", ",".join(fp(x) for x in have) or "-"))
            for i_, r in enumerate(arows):      # per row: the clause's inputs, so the calibration can say WHY a row read as it did (the false-fail rate is only meaningful with the reasons)
                L.append("GUARD-CALIB-ROW T-window arm=%s row=%d seed=%s rep=%s share=%s share_wrtt=%s nq=%s/%s diluted=%s lag_s=%s rtt_ms=%s wrtt_ms=%s period_s=%s unread=%s" % (
                    arm, i_, r.get("seed"), r.get("rep"), fp(r.get("twin_share")), fp(r.get("twin_share_wrtt")), r.get("twin_nq", "-"), r.get("twin_nw", "-"), r.get("twin_ndil", "-"),
                    fp(r.get("twin_lag")), r.get("twin_rtt", "-"), r.get("twin_wrtt", "-"), fp(r.get("twin_period")), (r.get("twin_unread") or "-").replace(" ", "_")))
    L.append(f"GUARD-SEAT BASE commit={reg['base_commit']} bin_sha={_bin_sha(allrows, ba) or '-'}")
    if reg.get("kcpu_arm"):      # batch 2's CPU seat (stage D's K arm)
        L.append(f"GUARD-SEAT KCPU commit={reg.get('kcpu_commit') or '-'} bin_sha={_bin_sha(allrows, 'K') or '-'}")
    if po.is_batch(reg) and po.has_mid(reg):      # 6.1: the stack minus its last member is a seat of its own (arm P)
        L.append(f"GUARD-SEAT MID commit={reg['mid_commit'] or '-'} bin_sha={_bin_sha(allrows, 'P') or '-'}")
    L.append(f"GUARD-SEAT CAND commit={reg['cand_commit'] or '-'} bin_sha={_bin_sha(allrows, ca) or '-'} engine_tree={reg.get('engine_tree') or '-'}")
    L.append(stages_line or "GUARD-STAGES required=%s closure=- depth=%d script=%s" % (",".join(po.stages_of(reg)), gs.DEPTH, gs.blob_sha()))
    if g_stage:
        L.append("GUARD-STAGE G hint=bulk live=%s verdict=%s p=%s" % (g_stage["live"], g_stage["verdict"], g_stage.get("p", "-")))
    law = reg.get("law")
    for (s, cell), c in sorted(res.stage_cells.items(), key=lambda kv: (fam.FAMILY_STAGES.index(kv[0][0]), kv[0][1])):
        delta = po.STAGE_DELTA.get(s, "unset")
        role = "veto" if c["role"] == "veto" and not c["unread_veto"] else ("reported" if c["unread_veto"] else "scored")
        L.append("GUARD-STAGE %s cell=%s hint=%s delta=%s live=%d/%d+%d/%d base_repair=%s law=%s law_reads=%s law_p=%s k=%d truth=%s role=%s" % (
            s, cell, po.STAGE_HINT[s], delta, c["live_c"], n_per_arm, c["live_b"], n_per_arm, _base_repair(c["base"]), law["token"].rstrip("=") if law else "none",
            c["law_reads"], fp(c["law_p"]), res.k, c["truth"]["verdict"] if c["truth"]["verdict"] != "UNREAD-LOWCOUNT" else "UNREAD-LOWCOUNT", role))
    for b in sorted(res.binds, key=lambda x: (x["bound"], x["stage"], x["cell"])):
        L.append("GUARD-BIND %s stage=%s cell=%s class=%s" % (b["bound"], b["stage"], b["cell"], b["class"]) + ("" if "mass" not in b else " calls=%d mass=%d" % (b["calls"], b["mass"]))
                 + ("" if "swept" not in b else " swept=%d released=%d pin_by_mass=%s" % (b["swept"], b["released"], "yes" if b["pin_by_mass"] else "no")))
    for c in sorted(res.copa, key=lambda x: (x["stage"], x["cell"], x["arm"])):      # the Copa cwnd cap: a reader's clamp, reported, never a class and never a pin
        L.append("GUARD-BIND copa-cap stage=%s cell=%s arm=%s rows=%d at_cap_min=%s at_cap_median=%s at_cap_max=%s class=REPORTED" % (c["stage"], c["cell"], c["arm"], c["n"], fp(c["min"]), fp(c["median"]), fp(c["max"])))
    for f in sorted(res.findings, key=lambda x: (x["finding"], x["stage"], x["cell"])):      # the sweep-horizon floor as its own finding (E15 ledger row), whatever the cell's role
        L.append("GUARD-FINDING %s bound=%s stage=%s cell=%s swept_mass=%d released_mass=%d pins_member1=%s" % (f["finding"], f["bound"], f["stage"], f["cell"], f["swept"], f["released"], "yes" if f["pins_member1"] else "no"))
    for c in res.clauses:
        L.append("GUARD-CLAUSE %s/%s/%s p=%s d80=%s cand_base=%s sided=%s" % (c["stage"], c["cell"], c["clause"], fp(c["p"]), fp(c["d80"]), fp(c["ratio"]), c["sided"]))
    L += u_lines(reg, res)
    for a in res.abs_lines:
        band = "UNBANDED" if a["band"] is None else "%.2f..%.2f" % a["band"]
        L.append("GUARD-ABS %s stage=%s cell=%s base=%s cand=%s band=%s verdict=%s%s" % (a["clause"], a["stage"], a["cell"], fspan(a["base"]), fspan(a["cand"]), band, a["verdict"], (" " + a["detail"]) if a.get("detail") else ""))
    for (s, cell), c in sorted(res.stage_cells.items(), key=lambda kv: (fam.FAMILY_STAGES.index(kv[0][0]), kv[0][1])):
        if c["role"] != "veto" or c["unread_veto"]:
            continue
        b = [rw.clause_value(r, "T-loss-not-worse") for r in c["base"]]
        d = [rw.clause_value(r, "T-loss-not-worse") for r in c["cand"]]
        b, d = [x for x in b if x is not None], [x for x in d if x is not None]
        pc = next((x for x in res.clauses if (x["stage"], x["cell"], x["clause"]) == (s, cell, "T-loss-not-worse")), None)
        L.append("GUARD-ABS T-loss-not-worse stage=%s cell=%s base=%s cand=%s band=UNBANDED verdict=%s" % (s, cell, fspan((min(b), max(b)) if b else None), fspan((min(d), max(d)) if d else None),
                                                                                                            "ABS-FAIL" if pc and res.fired[0][1] == "ABS-FAIL" and fam.P_FAMILY >= pc["p"] and res.family.get("argmin_label") == f"{s}/{cell}/T-loss-not-worse" else "ok"))
    for m in res.members:      # per member (6.1): the gauge's reading at every stage-cell, S against B in the member's registered direction, and the stage-cells where it ACTS
        L.append("GUARD-MEMBER %s token=%s predicted=%s acts=%s reads=%s" % (m["name"], m["token"].rstrip("="), m["direction"], ",".join(m["acts"]) or "none",
                                                                          ";".join("%s:%s:%s" % (k, v[0], fp(v[1])) for k, v in sorted(m["reads"].items()))) + ("".join(" silent=%s:B%d/%d,S%d/%d" % (k, s[0], s[2], s[1], s[3]) for k, s in sorted((m.get("silent") or {}).items()))))
    L += b2_lines(reg, res, stages) if reg.get("b2") else []
    for label, d in sorted(res.reported.items()):      # S-1 against B and S against S-1: the same statistic, reported, never decisive
        L.append("GUARD-REPORT %s family_p=%s clauses=%d argmin=%s verdict=%s" % (label.replace(" ", "_"), fp(d["p"]), d["clauses"], d["argmin"] or "-", d["verdict"]))
    if po.is_batch(reg) and po.has_mid(reg):
        L.append("GUARD-ATTRIBUTION %s" % ("S-1-FAILS" if res.attribution else "none"))
    for ro in res.readouts:
        L.append("GUARD-READOUT %s %s/%s p2=%s predicted=%s verdict=%s" % (ro["name"], ro["stage"], ro["cell"], fp(ro["p2"]), ro["predicted"], ro["verdict"]))
    if r2:      # stage E as R2 (twins BT and CT): R2-HOLD on S against B
        L.append("GUARD-R2 verdict=%s twins=%s p=%s%s" % (r2["verdict"], ",".join("%s:%d" % kv for kv in sorted(r2["n"].items())), ",".join("%s:%s" % (k, fp(v, 5)) for k, v in sorted(r2["p"].items())) or "-", (" why=" + r2["why"].replace(" ", "_")) if r2["why"] else ""))
    f = res.family
    conf = "none" if f["confirm"] == "none" else "pending" if f["confirm"] == "pending" else "p=" + fp(f["confirm"])
    L.append("GUARD-FAMILY clauses=%d p=%s argmin=%s trade=%s confirm=%s calibration=%s" % (f["n_clauses"], fp(f["p"]), f["argmin_label"] or "-", f["trade"], conf, f"SHOWN {calibration}" if calibration else "OWED"))
    if po.is_batch(reg) and any("T-window" in (m.get("fixes") or []) for m in reg["members"]):      # the BASE witness of the loss-feed member (no engine change): B's row-average fed / truth at A c8 leg 0, expected OUT of band (stored 1.20-3.22); a BASE inside the band means the defect is not visible on this row set
        bl = [tc.leg_reading(r, 0) for r in allrows if r.get("arm") == reg["base_arm"] and r.get("stage") == "A" and r.get("cell") == po.WIRE_CELL]
        bv = sorted(x["ratio"] for x in bl if x and x.get("ratio") is not None)
        med = bv[len(bv) // 2] if bv else None
        L.append("GUARD-BASE-WITNESS stage=A cell=%s leg=0 arm=%s fed_over_truth n=%d min=%s median=%s max=%s band=%.2f..%.2f witness=%s" % (
            po.WIRE_CELL, reg["base_arm"], len(bv), fp(bv[0]) if bv else "-", fp(med), fp(bv[-1]) if bv else "-", tc.BAND[0], tc.BAND[1],
            "UNREAD" if med is None else ("OUT-OF-BAND" if not tc.BAND[0] <= med <= tc.BAND[1] else "IN-BAND")))
    if partial:      # a session's own file: the stages it ran, not the record; its verdict line carries another name so nothing reads it as the guard's PASS
        L.append("GUARD-PARTIAL session=1 stages=%s (the record's verdict is the host re-score of every pulled run dir)" % ",".join(sorted(stages)))
    L.append(("GUARD-VERDICT-PARTIAL" if partial else "GUARD-VERDICT") + " %s default_off=%s cand=%s base=%s%s" % (res.verdict, "yes" if reg.get("default_off") else "no", reg["cand_commit"] or "-", reg["base_commit"],
                                                                                               " batch=%d" % len(reg["members"]) if po.is_batch(reg) else ""))
    return L


def u_lines(reg, res):
    """GUARD-U per non-paced stage-cell (paper 9.1), GUARD-RAIL per paced one, GUARD-FLOOR at R (no BL arm in this guard: unread) and GUARD-LADDER when the U class routed a failure.
    In offbulk-v2 the lines are a report (`decides=no`); in offbulk-v3 the rails and the class decide (`decides=yes`)."""
    dec = "yes" if reg.get("form") == po.FORM_U else "no"
    L = []
    for (s, cell), r in sorted((getattr(res, "u", None) or {}).items(), key=lambda kv: (fam.FAMILY_STAGES.index(kv[0][0]), kv[0][1])):
        if r.get("paced"):
            ra = r["rails"]
            L.append("GUARD-RAIL stage=%s cell=%s g=%s d=%s rails=%s role=%s decides=%s (paced: U's paced form is a proposal, paper 9.1)" % (
                s, cell, fp(ra["g"]), fp(ra["d"]), "ok" if ra["ok"] else ("BROKEN-" + "+".join(ra["broken"]) if ra["broken"] else "unread"), r["role"], dec))
        else:
            L.append(us.line(s, cell, r, "role=%s decides=%s" % (r["role"], dec)))
        if s == "R":
            L.append(us.floor_line(s, cell, [], []))
    lad = res.family.get("ladder")
    if lad:
        L.append("GUARD-LADDER state=%s argmin=%s p=%s dprime=%s dprime_p=%s rails=%s" % (lad["state"], res.family.get("argmin_label") or "-", fp(lad.get("p")), lad.get("dprime", "-"), fp(lad.get("dprime_p")),
                                                                                       "-" if "rails" not in lad else ("kept" if lad["rails"] else "broken")))
    return L


def write_guard(path, lines):
    """UTF-8, LF, a final newline: the bytes are the same on every OS."""
    with open(path, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")


def main(argv):
    if not argv or argv[0] not in ("score", "engine-tree"):
        print(__doc__)
        return 2
    if argv[0] == "engine-tree":
        rev, repo = "HEAD", "."
        it = iter(argv[1:])
        for a in it:
            if a == "--repo":
                repo = next(it)
            else:
                rev = a
        print(engine_tree_of(git_shas(rev, repo)))
        return 0
    regpath, rest = argv[1], argv[2:]
    reg = po.parse_registration(open(regpath, encoding="utf-8").read())
    stages, ledger, out, g_stage, conf_p, check, conf_c, flags = {}, None, None, None, None, None, None, {}
    rundirs, partial = [], False
    conf_abs, conf_rows, conf_ladder = {}, {}, None
    it = iter(rest)
    for a in it:
        if a == "--ledger":
            ledger = next(it)
        elif a == "--out":
            out = next(it)
        elif a == "--check":
            check = next(it)
        elif a == "--g":
            import json
            g_stage = json.load(open(next(it)))
        elif a == "--confirm-p":
            conf_p = float(next(it))
        elif a == "--confirm-c-p":
            conf_c = float(next(it))
        elif a == "--rundir":      # the run directory: its per-stage markers give the cut / aborted flags (a stage cut at LD_HARD, an ABORT-* marker)
            rundirs.append(next(it))      # repeatable: the record is scored from every pulled run dir (offbulk-1, -2, -3), and a marker in ANY of them counts
        elif a == "--aa":      # (the run dir's AA marker sets it too)
            flags["aa"] = True
        elif a == "--confirm-abs":      # <clause key>=true|false, e.g. `T-loss A/c2-100=true` is written `A/c2-100=true`; `T-window A/c8-100=false`: whether the confirmation run reproduced the absolute-clause finding
            k, _, v = next(it).rpartition("=")
            conf_abs[k] = (v.lower() == "true")
        elif a == "--confirm-rows":      # <stage>=<ld.log[,repl.log]>: the confirmation run's rows of a stage; the T-window clause is re-scored on them with the same quantifier (window_cell)
            s, _, p = next(it).partition("=")
            conf_rows[s] = [r for q in p.split(",") if q for r in rw.load_rows(q)]
        elif a == "--ladder":      # the HOLD-LADDER session's readings: <p of the stage's point again>,<delta'>,<U p of CAND at delta' against BASE>,<rails kept: yes|no>
            lp, ld_, ldp, lr = next(it).split(",")
            conf_ladder = {"p": float(lp), "dprime": ld_, "dprime_p": float(ldp), "rails": lr.lower() in ("yes", "true", "kept")}
        elif a == "--partial":      # a session's own file: the required-stage check is the record's (the host re-score of every pulled run dir)
            partial = True
        elif a == "--flag":
            k, _, v = next(it).partition("=")
            flags[k] = [x for x in v.split(",") if x] if k == "holds" else (v or True)
        else:
            s, _, p = a.partition("=")
            stages[s] = [r for q in p.split(",") if q for r in rw.load_rows(q)]
    owed = tc.load_owed(os.path.join(HERE, "truth_owed.txt"))
    c_rows = stages.pop("C", None)
    if c_rows is not None:      # stage C is not a family pool: its T1 verdict enters as a flag (a FAIL waits for its confirmation run, 3.3)
        import offbulk_c
        cres = offbulk_c.score_c(c_rows)
        if cres["fails"]:
            if conf_c is None:
                flags["holds"] = list(flags.get("holds") or []) + ["HOLD-CONFIRM"]
            elif conf_c <= 0.05:
                flags["c_fail"] = True
    for rundir in rundirs:
        am = os.path.join(rundir, "AMENDMENT-OB.txt")
        if os.path.exists(am):      # a seat the registration pins at the rehearsal (`CAND: (tip, at the rehearsal)`): its commit is the rehearsal's record
            for ln_ in open(am, encoding="utf-8", errors="replace"):
                m_ = re.match(r"BINSHA (\w+) \S+ commit=([0-9a-f]{8,40})", ln_)
                key_ = {"KCPU": "kcpu_commit", "MID": "mid_commit", "CAND": "cand_commit"}.get(m_.group(1)) if m_ else None
                if key_ and not reg.get(key_):
                    reg[key_] = m_.group(2)
        for sd in sorted(glob.glob(os.path.join(rundir, "*", ""))):
            nm = os.path.basename(os.path.dirname(sd))
            ab = [m for m in sorted(os.listdir(sd)) if m.startswith("ABORT-")]
            if ab:
                flags["aborted"] = ",".join(filter(None, [flags.get("aborted") if isinstance(flags.get("aborted"), str) else None, f"{nm}:{ab[0]}"]))
            if (os.path.exists(os.path.join(sd, "TRUNCATED")) or os.path.exists(os.path.join(sd, "NOT-STARTED"))) and nm != "bl":      # the reported BL pool is the session's last stage and decides nothing: a cut BL prints a short GUARD-BL (rows=n+n), it does not make the core's verdict TRUNCATED
                flags["cut"] = True
            if os.path.exists(os.path.join(sd, "STOP")):      # the envelope's STOP marker (fs_over > 0 on a gate-on row): a label that withholds PASS
                flags["stops"] = ",".join(filter(None, [flags.get("stops") if isinstance(flags.get("stops"), str) else None, nm]))
    if any(os.path.exists(os.path.join(d, "AA")) for d in rundirs):
        flags["aa"] = True
    sline = None
    if ledger:
        sline = gs.stages_line(gs.stage_rule(ledger, os.path.join(HERE, "guard_reads.yaml"), start=reg["ledger_rows"]))
    if not partial:      # GUARD-STAGES required= is enforced: a required stage with no rows is no pass (UNSCOREABLE), whatever the scored stages say
        req = (re.search(r"required=(\S*)", sline).group(1).split(",") if sline else list(po.core_of(reg)) + [s for s in po.EXT if s in (reg.get("extensions") or ())]) + [s for s in po.EXTRA if s in (reg.get("extra_stages") or ())]
        req += [s for s in po.core_of(reg) if s not in req]      # a core stage the registration lists beyond the ledger rule's (Q)
        have = set(stages) | ({"C"} if c_rows is not None else set())
        req = [s for s in req if s != "BL"]      # the reported BL pool is not a required stage: its row count is printed on its GUARD-BL line, a short pool never decides the verdict
        miss = [s for s in req if s and s != "T" and s not in have]
        arms_ = po.arms(reg)
        for s in req:      # rows per stage-cell and arm (the registered N), not the presence of the stage key: a stage with one cell or one arm missing is not a pass
            if s in have and s != "C" and s != "T":
                for cell in po.STAGE_CELLS[s]:
                    for a_ in po.cell_arms(reg, s, cell):      # stage E as R2 adds the twin arms (BT, CT) and runs 6 groups; batch 2's B0 only at its cells
                        n_ = sum(1 for r in stages[s] if r.get("cell") == cell and r.get("arm") == a_)
                        if n_ < po.stage_groups(reg, s):
                            miss.append(f"{s}/{cell}/{a_}({n_}<{po.stage_groups(reg, s)})")
            elif s == "C" and c_rows is not None:
                for cell in reg.get("c_cells") or (po.C2,):
                    for a_ in po.C_ARMS:
                        n_ = sum(1 for r in c_rows if r.get("cell") == cell and r.get("arm") == a_)
                        if n_ < min(po.C_ROWS_PER_ARM, po.N_GROUPS):
                            miss.append(f"C/{cell}/{a_}({n_}<{min(po.C_ROWS_PER_ARM, po.N_GROUPS)})")
        if ledger and "C" in req:      # the registered C cells must be the stage rule's (c8 too when the closure reads multipath)
            want_c = tuple(gs.stage_rule(ledger, os.path.join(HERE, "guard_reads.yaml"), start=reg["ledger_rows"])["cells"].get("C") or ())
            if want_c != tuple(reg.get("c_cells") or ()):
                flags["c_cells_mismatch"] = "registered %s, stage rule %s" % (",".join(reg.get("c_cells") or ()), ",".join(want_c))
        if miss:
            flags["missing_stages"] = ",".join(miss)
    # the windowed clause's confirmation: the same quantifier over the confirmation run's S rows at A c8 (reproduced = not IN-BAND)
    cw = [r.get("twin_share") for r in conf_rows.get("A", []) if r.get("arm") == reg["cand_arm"] and r.get("cell") == po.WIRE_CELL]
    if cw:
        conf_abs.setdefault(f"T-window A/{po.WIRE_CELL}", fam.window_cell(cw)["verdict"] != "IN-BAND")
    confirm = ({"p": conf_p} if conf_p is not None else {}) | ({"abs": conf_abs} if conf_abs else {}) | ({"ladder": conf_ladder} if conf_ladder else {})
    r2 = None
    if po.e_r2(reg) and stages.get("E"):      # R2-HOLD from stage E's twins: fired or unscoreable holds the guard (an unread R2 is never `did not fire`)
        import offbulk_b1
        r2 = offbulk_b1.score_r2(stages["E"])
        if r2["verdict"] == "FIRED":
            flags["r2_hold"] = True
        elif r2["verdict"] == "UNSCOREABLE":
            flags["holds"] = list(flags.get("holds") or []) + ["HOLD-R2"]
    kw_ = b2.m6_kwargs(reg)
    if reg.get("b2") and kw_ is not None and stages.get(kw_.get("cell", b2.M6_CELL)[0]) and b2.m6_bands(stages, **kw_)["harm"]:      # a no-harm band outside: M6-HARM-<clause> holds the in-flight fix for the owner
        flags["holds"] = list(flags.get("holds") or []) + ["HOLD-M6-HARM"]
    if reg.get("b2") and stages.get("E") and not po.e_r2(reg):      # stage E on plain rows (revision 2, decision 10: no R2): T-complete as an absolute clause
        e_ = b2.e_report(stages["E"])
        if e_["t_complete_fail"]:
            flags["abs_fails"] = list(flags.get("abs_fails") or []) + ["T-complete E/c2-100"]
    res = fam.score_guard(reg, stages, owed=owed, confirm=confirm or None, flags=flags)
    lines = guard_lines(reg, res, stages, registration_ref=regpath, g_stage=g_stage, stages_line=sline, aa=bool(flags.get("aa")), partial=partial, r2=r2)
    if check:      # the CI re-score: the committed guard.txt must equal what the scorer writes from the committed run directory, byte for byte
        want = open(check, "rb").read()
        got = (chr(10).join(lines) + chr(10)).encode("utf-8")
        print("GUARD-RESCORE " + ("MATCH" if got == want else "DIFFER"))
        return 0 if got == want else 1
    if out:
        write_guard(out, lines)
    else:
        print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
