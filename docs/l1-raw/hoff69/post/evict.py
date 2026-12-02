"""Post-data (plan 69b, reg-handoff-gate section 17.8, "Send-buffer evictions counted as loss", ledger E06,
rate-defect-loss-feed-local-drops): per row and leg, quinn's send-buffer evictions dgq<i>[full=] at the end of the
row and the fed loss over the per-datagram truth.
Run: python -I evict.py <stage-dir>   (the folder that holds diag-ld/: plan 69b's k/ or a/; stored: plan 68's rep68/,
68r's rep68r/ (K and A rows), VM batch 1's sa/ from sa-diag-ld.tgz)

Method: scratchpad ledger-plan/inputs-work/plc_rows.py (the reviewed E06 check).
- full, hand, tx: dgq<i>[hand= tx= full= err=] of the client's [DIAG] lines, the last value seen per leg (end of row).
- fed loss: p<i> plc=, the last value seen per leg (the loss rate the rate law is fed); truth: drv.out [TRUTH] leg=<i> loss=
  (lost / egress datagrams, per datagram on the wire). ratio = plc / truth loss, compared unrounded.
- fed - lost = plc * hand - [TRUTH] lost: the excess the feed counts over the wire, beside full.
Registered prediction (reported only, decides nothing in plan 69):
  P1: on every c8 B and R4 row, leg 0 reads full > 0 and fed/truth > 1.10;
  P2: on every G row (every leg), full = 0 and fed/truth in [0.99, 1.01].
Rows of other arms (Z, 68r's Q, VM batch 1's B0/S1/S2) are printed and summarised, never in a prediction."""
import glob, os, re, statistics as st, sys

CELLS = ("c2-100", "c8-100")
NAME = re.compile(r'^(c\w+-\d+)@def-([A-Z0-9]+)-s(\d+)-r(\d+)-a(\d+)-c\.log$')


def die(msg):
    sys.exit(f"evict: refusing {sys.argv[1] if len(sys.argv) > 1 else '?'}: {msg}")


SCHEMES = (      # (scheme, arm pattern, stage group or None (= the folder), class per arm letter); a folder takes the first scheme ALL its arms match
    ("69", r'(B|G|R4|Z)', None, None),                                         # plan 69b: B G R4 (stage K) / B G Z (stage A)
    ("68", r'([BRG])([KA])([28])', 2, {"B": "B", "R": "R4", "G": "G"}),        # plan 68 rep68: BASE / R4 / GATE x K / A x c2 / c8
    ("68r", r'([GQBR])(K|A|LR|PC)(\d?)', 2, {"B": "B", "R": "R4", "G": "G", "Q": "Q"}),   # plan 68r: G, Q (gate on quinn's BBR), B, R
    ("67", r'(B0|S1|S2)', None, None),                                         # plan 67 / VM batch 1 stage A seats (all Auto)
)


def arm_class(arm, scheme):
    """-> (scheme, stage, class) of a row's arm under a folder scheme; None if it does not match."""
    for name, pat, grp, cls in SCHEMES:
        if name != scheme:
            continue
        m = re.fullmatch(pat, arm)
        if not m:
            return None
        if cls is None:
            return (name, "A" if name == "67" else None, arm)
        return (name, m.group(grp), cls[m.group(1)])
    return None


def stage_rows(d):
    rd = os.path.join(d, 'diag-ld')
    note = ''
    if not os.path.isdir(rd):
        rd = os.path.join(d, 'diag-smoke')
        note = 'rows from diag-smoke/ (rehearsal smoke rows, not data)'
        if not os.path.isdir(rd):
            die("no diag-ld/ (or diag-smoke/) folder: not a stage directory")
    rows = {}
    for f in sorted(glob.glob(os.path.join(rd, '*-c.log'))):
        m = NAME.match(os.path.basename(f))
        if not m:
            die(f"row file {os.path.basename(f)} does not parse as <cell>@def-<arm>-s<seed>-r<rep>-a<n>")
        cell, arm, seed, rep, att = m.groups()
        drv = f[:-len('-c.log')] + '-drv.out'
        if not os.path.exists(drv):
            die(f"{os.path.basename(f)} has no -drv.out")
        slot = (cell, arm, seed, rep)
        if slot not in rows or int(att) > rows[slot]['att']:      # a replaced slot: its last attempt is the row read
            rows[slot] = dict(cell=cell, arm=arm, seed=seed, rep=rep, att=int(att), cls=None, clog=f, drv=drv)
    if not rows:
        die("no rows")
    arms = sorted({r['arm'] for r in rows.values()})
    scheme = next((n for n, *_ in SCHEMES if all(arm_class(a, n) for a in arms)), None)
    if scheme is None:
        die(f"arms {arms} fit no known stage scheme ({', '.join(n for n, *_ in SCHEMES)})")
    for r in rows.values():
        r['cls'] = arm_class(r['arm'], scheme)
    rows = list(rows.values())
    want = {"K": ("bulk",), "A": ("auto",)}
    if scheme == "69":
        arms = {r['arm'] for r in rows}
        if arms <= {"B", "G", "R4"} and "R4" in arms:
            stage = "K"
        elif arms <= {"B", "G", "Z"} and "Z" in arms:
            stage = "A"
        else:
            die(f"arms {sorted(arms)} / cells {sorted({r['cell'] for r in rows})}: not plan 69b's stage K (B G R4) or A (B G Z)")
        for r in rows:
            r['cls'] = ("69", stage, r['arm'])
    rows = [r for r in rows if r['cls'][1] in want]               # 68 / 68r folders also hold LR and PC rows: K and A only
    if not rows:
        die("no stage K or A row")
    for r in rows:
        t = open(r['drv'], errors='replace').read()
        h = re.search(r'RWM-C perf .*?hint=(\w+).*?\((\d+) x \d+\)', t)
        if r['cell'] not in CELLS:
            die(f"{r['cell']}@{r['arm']}: stages K and A are c2-100 and c8-100 only")
        if not h or h.group(1) not in want[r['cls'][1]] or int(h.group(2)) != 600_000_000:
            die(f"{r['cell']}@{r['arm']} s{r['seed']} r{r['rep']}: driver header {h.group(0)[:80] if h else 'missing'}; "
                f"stage {r['cls'][1]} is {want[r['cls'][1]][0]} 600 MB")
        r['drv_text'] = t
    return rows, scheme, note


def read_row(r):
    """-> ({leg: dict(full, hand, tx, plc, truth, lost, ratio)}, missing fields)."""
    tr = {}
    for m in re.finditer(r'\[TRUTH\] leg=(\d+) .*?egress_dgrams=(\d+).*? lost=(\d+) loss=([0-9.]+)', r['drv_text']):
        tr[int(m.group(1))] = (int(m.group(2)), int(m.group(3)), float(m.group(4)))
    dq, plc, seen = {}, {}, False      # the last value seen per leg (plc_rows.py), so a cut last line does not read as a missing field
    for l in open(r['clog'], errors='replace'):
        if l.startswith('[DIAG] '):
            seen = True
            for m in re.finditer(r'dgq(\d+)\[hand=(\d+) tx=(\d+) full=(\d+) err=(\d+)', l):
                dq[int(m.group(1))] = tuple(int(x) for x in m.groups()[1:])
            for m in re.finditer(r'p(\d+):infl=.*?plu=[0-9.]+ plc=([0-9.]+)', l):
                plc[int(m.group(1))] = float(m.group(2))
    missing = set()
    if not seen:
        return {}, {'[DIAG] line'}
    if not tr:
        missing.add('drv [TRUTH] leg=<i> lost= loss=')
    if not dq:
        missing.add('dgq<i>[hand= tx= full= err=]')
    if not plc:
        missing.add('p<i> plc=')
    out = {}
    for i in sorted(set(tr) | set(dq) | set(plc)):
        hand, tx, full, err = dq.get(i, (None,) * 4)
        egress, lost, loss = tr.get(i, (None,) * 3)
        p = plc.get(i)
        ratio = p / loss if (p is not None and loss) else None
        fed_ex = p * hand - lost if (p is not None and hand is not None and lost is not None) else None
        out[i] = dict(full=full, hand=hand, B=(hand - tx) if hand is not None else None, plc=p, truth=loss, ratio=ratio, ex=fed_ex)
    return out, missing


def f(x, nd=4):
    return '-' if x is None else (f"{x:.{nd}f}" if isinstance(x, float) else str(x))


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    rows, scheme, note = stage_rows(sys.argv[1])
    print(f"EVICT scheme={scheme} rows={len(rows)}{'  ' + note if note else ''}")
    print("NOTE every row on disk is read, a replaced slot at its replacement (-a11); row status (LIVE / VOID) is the ledger's, not read here")
    per = {}
    p1, p2 = [], []
    unread = set()
    for r in sorted(rows, key=lambda r: (r['cls'][1], r['cell'], r['cls'][2], int(r['seed']), int(r['rep']))):
        legs, missing = read_row(r)
        dm = re.search(r'"dnf":(\d+)', r['drv_text'])
        if dm and dm.group(1) != '0':
            print(f"DNF {r['cell']} {r['arm']} s{r['seed']} r{r['rep']} a{r['att']}: dnf={dm.group(1)} (its end-of-row counters cover a cut row)")
        unread |= missing
        stg, cls = r['cls'][1], r['cls'][2]
        for i, v in legs.items():
            print(f"ROW {stg} {r['cell']} {cls:2s} ({r['arm']}) s{r['seed']} r{r['rep']} a{r['att']} leg{i}: full={f(v['full'])} hand={f(v['hand'])} "
                  f"B_end={f(v['B'])} plc={f(v['plc'])} truth={f(v['truth'], 6)} fed/truth={f(v['ratio'])} fed-lost={f(v['ex'], 0)}")
            per.setdefault((stg, r['cell'], cls, i), []).append(v)
            tag = f"{stg} {r['cell']} {cls} ({r['arm']}) s{r['seed']} r{r['rep']} leg{i}"
            if r['cell'] == 'c8-100' and cls in ('B', 'R4') and i == 0:
                ok = None if (v['full'] is None or v['ratio'] is None) else (v['full'] > 0 and v['ratio'] > 1.10)
                p1.append((ok, tag, v))
            if cls == 'G':
                ok = None if (v['full'] is None or v['ratio'] is None) else (v['full'] == 0 and 0.99 <= v['ratio'] <= 1.01)
                p2.append((ok, tag, v))
    print()
    for (stg, cell, cls, i), v in sorted(per.items()):
        rr = [x['ratio'] for x in v if x['ratio'] is not None]; fu = [x['full'] for x in v if x['full'] is not None]
        ex = [x['ex'] for x in v if x['ex'] is not None]
        print(f"CELL {stg} {cell} {cls:2s} leg{i}: rows {len(v)}  fed/truth min/med/max "
              + (f"{min(rr):.2f}/{st.median(rr):.2f}/{max(rr):.2f}  rows above 1.10: {sum(x > 1.10 for x in rr)}" if rr else '-')
              + (f"  full= min/med/max {min(fu)}/{int(st.median(fu))}/{max(fu)}  rows full>0: {sum(x > 0 for x in fu)}" if fu else '  full= -')
              + (f"  fed-lost med {st.median(ex):.0f}" if ex else ''))
    print()
    for name, lines, text in (("P1", p1, "every c8 B and R4 row: leg 0 full > 0 and fed/truth > 1.10"),
                              ("P2", p2, "every G row, every leg: full = 0 and fed/truth in [0.99, 1.01]")):
        if not lines:
            print(f"PRED69B {name} {text}: UNREAD (no such row in this folder)")
            continue
        bad = [x for x in lines if x[0] is False]; unr = [x for x in lines if x[0] is None]; nread = len(lines) - len(unr)
        verdict = 'UNREAD (no field)' if not nread else ('FAIL' if bad else 'PASS')
        print(f"PRED69B {name} {text}: {nread - len(bad)}/{nread} read rows hold, {len(unr)} UNREAD -> {verdict}")
        for _, tag, v in bad:
            print(f"  MISS {tag}: full={f(v['full'])} fed/truth={f(v['ratio'])}")
        for _, tag, v in unr:
            print(f"  UNREAD {tag}: full={f(v['full'])} fed/truth={f(v['ratio'])}")
    print("FIELDS " + ('all read' if not unread else 'UNREAD (no field): ' + ', '.join(sorted(unread))))


if __name__ == '__main__':
    main()
