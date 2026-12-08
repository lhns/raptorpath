#!/usr/bin/env python3
"""Stage T of the leg-rejoin guard: the ledger reader and verdict (docs/derivations/rejoin-vm-guard-registration.md 3; vm-batch-1-registration.md 3.3). The battery is tun_rj_battery.sh, the tables plan_rejoin.py
(t-pairs, T_*); s_rejoin.py dispatches plan rjT here (score, smoke, stops), so the session's final label (s_rejoin.final) reads this stage like the outage stages.

    s_rejoin_t.py score <ledger>     REJOINREPORT / REJOINCLAUSE / REJOINVOIDS / REJOINSTAGE stage=t (HOLDS | REFUTED | NOT SHOWN)
    s_rejoin_t.py smoke <ledger>     the rehearsal's check: SMOKE-PASS | SMOKE-FAIL (rc 0 / 1)

Two claims, scored separately (a stage is HOLDS iff both hold and every read was possible):
  transfers  per (hint): every S transfer completes wherever B's does (S's completed rep numbers contain B's), the tunnel of an S invocation comes up, TUNPIPE reads the invocation's hint at both ends, TUNSHA is the seat's
             binary (when LD_SHA_<seat> is given), and `[RJ] refused` is 0 or absent in the S invocation's logs. An S invocation that fails where B's came up, a pipe on another hint, a changed binary or refused > 0 REFUTES;
             an invocation neither seat could bring up, or one whose TUNPIPE is unread, is NOT SHOWN (no transfer read).
  mixed      B client / S server and S client / B server: neither tunnel comes up and no transfer completes (a mixed pair that carries a transfer REFUTES); the refusal is READ: the engine's handshake text
             (plan_rejoin.T_REFUSAL_RE) in either end's log, or `[RJ] refused` >= 1 on the S end. A pair that did not come up with no refusal text anywhere is NOT SHOWN (the failure is unattributed).
  machine    per (hint): both seats' invocations ran the shipped default, the `new` machine: [GATES] RWM_HOFF_GATE=1 and the burst-robust controller echo at BOTH ends (the battery's TRJMACH line; stage T has no replacement
             rule, so a disagreeing invocation is VOID-MACHINE-ROW: its hint's other reads are not taken and the hint reads NOT SHOWN). A missing TRJMACH line is the same void.
A ledger without TRJDONE (the battery was cut) reads NOT SHOWN (TRUNCATED). Reads that this scorer cannot make from a real v11 binary are listed in its report as `UNVERIFIED-READ`: the `[RJ]` readout under `run` mode and the exact
refusal text on a live pair were established from the engine's source and the host stubs only (no VM contact)."""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import plan_rejoin as pr  # noqa: E402

LABEL_ORDER = ("REFUTED", "NOT SHOWN", "HOLDS")


def _kv(line):
    return dict(re.findall(r"(\w+)=(\S*)", line))


def parse(text):
    """-> dict(inv {(seat, hint): {...}}, mix [{...}], done bool). A transfer invocation spans TRJSEAT ... TRJRJ."""
    inv, mix, cur, done = {}, [], None, False
    for ln in text.splitlines():
        if ln.startswith("TRJSEAT "):
            k = _kv(ln)
            cur = inv.setdefault((k["seat"], k["hint"]), {"sha": None, "pipe": None, "reps": {}, "bringup_fail": False, "rj_cli": None, "rj_srv": None, "ended": False, "mach": None})
        elif cur is not None and ln.startswith("TUNSHA "):
            cur["sha"] = ln.split()[1]
        elif cur is not None and ln.startswith("TUNPIPE "):
            cur["pipe"] = _kv(ln)
        elif cur is not None and ln.startswith("TUN-BRINGUP-FAIL"):
            cur["bringup_fail"] = True
        elif cur is not None and ln.startswith("TUNREP "):
            m = re.match(r"TUNREP label=\S+ rep=(\d+) rc=(-?\d+) (.*)$", ln)
            if m:
                cur["reps"][int(m.group(1))] = ('"nodata"' not in m.group(3) and int(m.group(2)) == 0)
        elif cur is not None and ln.startswith("TRJEND "):
            cur["ended"] = True
            cur["rc"] = int(_kv(ln).get("rc", "0") or 0)
        elif cur is not None and ln.startswith("TRJRJ "):
            k = _kv(ln)
            cur["rj_cli"], cur["rj_srv"] = k.get("cli"), k.get("srv")
            cur = None
        elif ln.startswith("TRJMACH "):
            k = _kv(ln)
            inv.setdefault((k["seat"], k["hint"]), {"sha": None, "pipe": None, "reps": {}, "bringup_fail": False, "rj_cli": None, "rj_srv": None, "ended": False, "mach": None})["mach"] = k
        elif ln.startswith("TRJMIXREAD "):
            mix.append(_kv(ln))
        elif ln.startswith("TRJDONE"):
            done = True
    return {"inv": inv, "mix": mix, "done": done and "LD-BATTERY-TRUNCATED" not in text}


def _num(x):
    return int(x) if x not in (None, "", "-") and str(x).lstrip("-").isdigit() else None


def machine_problems(inv):
    """-> [problems] of one invocation's machine reading: the `new` machine = gate 1 and the burst-robust echo at both ends (the shipped default; stage T sets no env)."""
    m = inv["mach"]
    if m is None:
        return ["no TRJMACH line (the machine was not read)"]
    out = []
    for e in ("cli", "srv"):
        if m.get(f"{e}_gate") != pr.GATE_DEFAULT:
            out.append(f"[GATES] RWM_HOFF_GATE={m.get(f'{e}_gate')} at the {'client' if e == 'cli' else 'server'} end (want {pr.GATE_DEFAULT})")
        if m.get(f"{e}_cc") != pr.CC_DEFAULT:
            out.append(f"controller echo {m.get(f'{e}_cc')} at the {'client' if e == 'cli' else 'server'} end (want {pr.CC_DEFAULT})")
    return out


def _clauses(p, smoke=False):
    """-> [(name, 'ok' | 'FAIL' | 'UNREAD', detail)] in a fixed order; the stage label follows from them."""
    out = []
    hints = pr.T_SMOKE_HINTS if smoke else pr.T_HINTS
    for h in hints:
        b, s = p["inv"].get(("B", h)), p["inv"].get(("S", h))
        if b is None or s is None:
            out.append((f"transfers/{h}", "UNREAD", "an invocation is missing from the ledger"))
            continue
        prob = [f"{seat}: {x}" for seat, inv in (("B", b), ("S", s)) for x in machine_problems(inv) if not inv["bringup_fail"]]
        if prob:
            out.append((f"machine/{h}", "UNREAD", "VOID-MACHINE-ROW: " + "; ".join(prob)))
            continue
        out.append((f"machine/{h}", "ok", f"both seats ran the default machine: [GATES] RWM_HOFF_GATE={pr.GATE_DEFAULT}, controller {pr.CC_DEFAULT}, at both ends"))
        b_done = {r for r, ok in b["reps"].items() if ok}
        s_done = {r for r, ok in s["reps"].items() if ok}
        if b["bringup_fail"] and s["bringup_fail"]:
            out.append((f"completes/{h}", "UNREAD", "ABORT-BRINGUP-T: neither seat brought the tunnel up"))
        elif s["bringup_fail"]:
            out.append((f"completes/{h}", "FAIL", "S's tunnel did not come up where B's did"))
        elif b_done - s_done:
            out.append((f"completes/{h}", "FAIL", f"B completed reps {sorted(b_done)} but S only {sorted(s_done)}"))
        elif not s_done:
            out.append((f"completes/{h}", "UNREAD", "no S transfer completed and none of B's did"))
        else:
            out.append((f"completes/{h}", "ok", f"S completed {len(s_done)} of {len(s['reps'])} (B {len(b_done)})"))
        if s["bringup_fail"]:
            out.append((f"pipe/{h}", "UNREAD", "no tunnel, no TUNPIPE"))
        else:
            pc = (s["pipe"] or {}).get("cli", "-"), (s["pipe"] or {}).get("srv", "-")
            if "-" in pc:
                out.append((f"pipe/{h}", "UNREAD", f"TUNPIPE cli={pc[0]} srv={pc[1]}"))
            elif all(x.rsplit("/", 1)[-1] == h for x in pc):
                out.append((f"pipe/{h}", "ok", f"cli={pc[0]} srv={pc[1]}"))
            else:
                out.append((f"pipe/{h}", "FAIL", f"want hint {h}: cli={pc[0]} srv={pc[1]}"))
        want = os.environ.get("LD_SHA_S", "")
        if want and s["sha"] and s["sha"] != want:
            out.append((f"binary/{h}", "FAIL", f"TUNSHA {s['sha'][:16]} is not the seat S sha {want[:16]}"))
        rj = [_num(s["rj_cli"]), _num(s["rj_srv"])]
        if any(x is not None and x > 0 for x in rj):
            out.append((f"refused/{h}", "FAIL", f"[RJ] refused cli={s['rj_cli']} srv={s['rj_srv']} on a same-version pair"))
        else:
            out.append((f"refused/{h}", "ok", f"[RJ] refused cli={s['rj_cli']} srv={s['rj_srv']} (`-` = no [RJ] line: zero by absence, UNVERIFIED-READ under run mode)"))
    seen = {(m.get("cli"), m.get("srv")): m for m in p["mix"]}
    for c, s_ in pr.T_MIXED:
        m = seen.get((c, s_))
        name = f"mixed/{c}-client-{s_}-server"
        if m is None:
            out.append((name, "UNREAD", "the pair is missing from the ledger"))
            continue
        if m.get("up") != "0" or (_num(m.get("reps")) or 0) > 0:
            out.append((name, "FAIL", f"the mixed pair carried a tunnel: up={m.get('up')} reps={m.get('reps')}"))
            continue
        refused_s = [_num(m.get("rj_cli")) if c == "S" else None, _num(m.get("rj_srv")) if s_ == "S" else None]
        n = (_num(m.get("mismatch_cli")) or 0) + (_num(m.get("mismatch_srv")) or 0)
        if n >= 1 or any(x is not None and x >= 1 for x in refused_s):
            out.append((name, "ok", f"no tunnel; refusal read: mismatch lines cli={m.get('mismatch_cli')} srv={m.get('mismatch_srv')} text={m.get('text')} [RJ] refused cli={m.get('rj_cli')} srv={m.get('rj_srv')}"))
        else:
            out.append((name, "UNREAD", "no tunnel but no refusal text and no [RJ] refused >= 1 at either end: the failure is unattributed"))
    return out


def label_of(cl, done):
    vals = [v for _, v, _ in cl]
    why = [f"{n}: {d}" for n, v, d in cl if v != "ok"]
    if "FAIL" in vals:
        return "REFUTED", [w for w, (_, v, _) in zip(why, [c for c in cl if c[1] != "ok"]) if v == "FAIL"]
    if "UNREAD" in vals or not done:
        return "NOT SHOWN", ([] if done else ["TRUNCATED: the battery did not reach TRJDONE"]) + [w for w, (_, v, _) in zip(why, [c for c in cl if c[1] != "ok"]) if v == "UNREAD"]
    return "HOLDS", []


def score(path, out=sys.stdout):
    text = open(path, errors="replace").read()
    p = parse(text)
    w = lambda s: print(s, file=out)  # noqa: E731
    cl = _clauses(p)
    w(f"REJOINREPORT stage=t plan={pr.T_PLAN} invocations={len(p['inv'])} mixed={len(p['mix'])} done={int(p['done'])}")
    for (seat, hint), v in sorted(p["inv"].items()):
        w(f"REJOINROW stage=t seat={seat} hint={hint} reps_done={sum(1 for ok in v['reps'].values() if ok)}/{len(v['reps'])} bringup_fail={int(v['bringup_fail'])} pipe={(v['pipe'] or {}).get('cli', '-')},{(v['pipe'] or {}).get('srv', '-')} rj_cli={v['rj_cli']} rj_srv={v['rj_srv']}")
    for m in p["mix"]:
        w(f"REJOINROW stage=t mixed cli={m.get('cli')} srv={m.get('srv')} up={m.get('up')} reps={m.get('reps')} mismatch_cli={m.get('mismatch_cli')} mismatch_srv={m.get('mismatch_srv')} text={m.get('text')} rj_cli={m.get('rj_cli')} rj_srv={m.get('rj_srv')}")
    for n, v, d in cl:
        w(f"REJOINCLAUSE stage=t {n}={v} {d}")
    for (seat, hint), v in sorted(p["inv"].items()):
        if v["bringup_fail"]:
            w(f"ABORT-BRINGUP-T seat={seat} hint={hint} (tun_bulk.sh could not bring the tunnel up in 3 attempts: no transfer clause is read for this invocation)")
    nv = sum(1 for n, v, d in cl if n.startswith("machine/") and v != "ok")
    w(f"REJOINVOIDS stage=t VOID-MACHINE-ROW={nv} slots_replaced=0 (stage T has no replacement rule: a failed read is NOT SHOWN, a violated clause REFUTED, a machine disagreement VOID-MACHINE-ROW)")
    w("REJOINREPORT stage=t UNVERIFIED-READ `[RJ]` under `raptorpath run` and the live refusal text were established from source and host stubs only; the rehearsal's mixed rows are their first sight")
    label, why = label_of(cl, p["done"])
    w(f"REJOINSTAGE stage=t {label}" + (" -- " + "; ".join(why) if why else ""))
    return 0


def smoke(path, out=sys.stdout):
    text = open(path, errors="replace").read()
    p = parse(text)
    cl = _clauses(p, smoke=True)
    bad = [f"{n}: {d}" for n, v, d in cl if v != "ok"]
    if not p["done"]:
        bad.append("the smoke ledger has no TRJDONE")
    if bad:
        print("SMOKE-FAIL " + "; ".join(bad), file=out)
        return 1
    print(f"SMOKE-PASS plan {pr.T_PLAN}: {len(p['inv'])} transfer invocation(s) came up and completed, {len(p['mix'])} mixed pair(s) refused with the refusal read", file=out)
    return 0


def stops(ledger, out=sys.stdout):
    t = open(ledger, errors="replace").read() if os.path.exists(ledger) else ""
    marks = []
    for pat in ("ABORT-SHA", "ABORT-SEAT", "ABORT-BRINGUP-T", "TUN-BRINGUP-FAIL", "TUN-BRINGUP-RETRY", "LD-BATTERY-TRUNCATED"):
        n = len(re.findall(r"^" + pat, t, re.M))
        if n:
            marks.append(f"{pat}={n}")
    if "TRJDONE" not in t:
        marks.append("no-TRJDONE")
    print("STOPS-REJOIN " + (" ".join(marks) if marks else "none"), file=out)
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ("score", "smoke", "stops"):
        print(__doc__)
        return 2
    try:
        return {"score": score, "smoke": smoke, "stops": stops}[argv[0]](argv[1])
    except Exception as e:      # a scorer fault is its own abort, never a label
        print(f"ABORT-SCORE stage=t plan={pr.T_PLAN} {type(e).__name__}: {e}")
        return 4


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
