"""Post-data (plan 69b, reg-handoff-gate section 17.8, "Our BBR alone, stage K"): per-row goodput and per min-filter
epoch link fill of the bbr_rs controller on stage K's R4 and B rows (c2-100 and c8-100, Bulk, 600 MB).
Run: python -I epochfill.py <stage-dir>   (the folder that holds diag-ld/: plan 69b's k/, or plan 68's rep68/)

Method: the reviewed diagnosis cc-defect-bbrrs-c2-goodput (scratchpad bbrgp-scripts/epoch.py, wire.py; advrev tick.py).
- goodput = drv.out summary mean_mbps; link idle = row seconds - netem Sent bytes * 8 / rate (cli<i>).
- epoch: the [QCC] min filter's lifetime between ProbeRtt episodes (a new epoch when qrn steps or qm=R; qm=R ticks
  are left out). Each epoch is split by phase: SD = Startup/Drain ticks, BW = ProbeBw ticks (the review: RK2 r3's
  window-bound stretch is its ProbeBw part, 6.4-10.4 s, not the Startup part before it).
- a [DIAG] tick k takes mode, qrn and m^ from the [QCC] line printed after tick k+1 (QCC_LAG; evidence in epochs());
  epoch.py took the line before tick k. An epoch prints [start of its first tick's interval, its last tick].
- per epoch, over its [DIAG] ticks with t >= TMIN: m^ = median qrt_us, W = median qcwnd, B = median (hand - tx) of
  dgq<i>; fill = socket datagrams sent (dgq tx delta) / link capacity, capacity = rate / (wire bytes per netem pkt * 8)
  / (1 - [TRUTH] loss) per second of the tick (us=). deficit = (capacity - sent) / datagram rate, in seconds.
- B rows run quinn's BBR (main): no [QCC] line, so only goodput and link idle are read there.
Registered readouts (reported only, decide nothing): c2 goodput R4/B median 0.989 (range 0.979-0.996); every epoch
with fill < 0.95 has m^ <= 5.5 ms and B >= 98 (scope: c2 R4 rows, leg 0, ProbeBw epochs, as diagnosis section 9 states
it; the SD parts and c8 are printed beside it); c8 goodput R4/B within +-1 %. c8 in-order delay R4/B is
s69_report.py's RATIO69 line, not read here."""
import glob, os, re, statistics as st, sys

TMIN = 0.5            # the diagnosis' epochs start at 0.5 s (its table: "0.5-10.3 s")
FILL_LIM, MHAT_LIM, B_LIM = 0.95, 5.5, 98
CELLS = ("c2-100", "c8-100")
NAME = re.compile(r'^(c\w+-\d+)@def-([A-Z0-9]+)-s(\d+)-r(\d+)-a(\d+)-c\.log$')


def die(msg):
    sys.exit(f"epochfill: refusing {sys.argv[1] if len(sys.argv) > 1 else '?'}: {msg}")


SCHEMES = (      # (scheme, arm pattern, stage group or None (= the folder), class per arm letter); a folder takes the first scheme ALL its arms match
    ("69", r'(B|G|R4|Z)', None, None),                                         # plan 69b: B G R4 (stage K) / B G Z (stage A)
    ("68", r'([BRG])([KA])([28])', 2, {"B": "B", "R": "R4", "G": "G"}),        # plan 68 rep68: BASE / R4 / GATE x K / A x c2 / c8
    ("68r", r'([GQBR])(K|A|LR|PC)(\d?)', 2, {"B": "B", "R": "R4", "G": "G", "Q": "Q"}),   # plan 68r: G, Q (gate on quinn's BBR), B, R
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


def header(drv):
    t = open(drv, errors='replace').read()
    h = re.search(r'RWM-C perf .*?hint=(\w+).*?\((\d+) x \d+\)', t)
    return t, (h.group(1) if h else None), (int(h.group(2)) if h else None)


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
    return rows, scheme, note


def k_rows(d):
    rows, scheme, note = stage_rows(d)
    if scheme == "69":
        arms = {r['arm'] for r in rows.values()}
        if not arms <= {"B", "G", "R4"} or "R4" not in arms:
            die(f"arms {sorted(arms)}: plan 69b's stage K holds B, G, R4 (stage A holds Z, not R4)")
    sel = [r for r in rows.values() if (scheme == "69" or r['cls'][1] == "K") and r['cls'][2] in ("B", "R4")]
    if not any(r['cls'][2] == "R4" for r in sel):
        die(f"no stage-K R4 row (scheme {scheme}: arms {sorted({r['arm'] for r in rows.values()})})")
    for r in sel:
        t, hint, nbytes = header(r['drv'])
        if r['cell'] not in CELLS:
            die(f"{r['cell']}@{r['arm']}: stage K is c2-100 and c8-100 only")
        if hint != 'bulk' or nbytes != 600_000_000:
            die(f"{r['cell']}@{r['arm']} s{r['seed']} r{r['rep']}: driver header hint={hint} bytes={nbytes}; stage K is Bulk 600 MB")
        r['drv_text'] = t
    return sel, scheme, note


def legs_wire(t):
    """per leg: (rate Mbit, link datagram rate incl. lost, busy s, truth loss)."""
    out = {}
    for m in re.finditer(r'QDISC cli(\d+): .*?rate (\d+)Mbit.*?Sent (\d+) bytes (\d+) pkt', t):
        i, rate, by, pk = int(m.group(1)), int(m.group(2)), int(m.group(3)), int(m.group(4))
        lm = re.search(rf'\[TRUTH\] leg={i} .*?loss=([0-9.]+)', t)
        loss = float(lm.group(1)) if lm else None
        out[i] = dict(rate=rate, busy=by * 8 / (rate * 1e6), loss=loss,
                      link=(rate * 1e6 / (by / pk * 8) / (1 - loss)) if (loss is not None and pk) else None)
    return out


def split_legs(line, key):
    """' p<i>:<key>=' segments of one gauge line -> {i: segment text}."""
    pos = [(int(m.group(1)), m.start()) for m in re.finditer(rf'\bp(\d+):{key}=', line)]
    return {i: line[s:(pos[k + 1][1] if k + 1 < len(pos) else len(line))] for k, (i, s) in enumerate(pos)}


QCC_LAG = -1      # the [QCC] line that describes [DIAG] tick k is the one printed after tick k + QCC_LAG (see the docstring)


def epochs(r, wire):
    """-> ({leg: [epoch dict]}, missing fields) from the client log, per leg, SD/BW phases split.
    Pairing (a stated deviation from epoch.py, which takes the last [QCC] line BEFORE tick k, i.e. tick k-1's): at a
    ProbeRtt tick quinn's window is f*b^*m^ = 0.75*qbw*qrt_us, and on the stored plan-68 R4 K rows (and the 69 rehearsal
    R4 smoke row) that equality holds with the [QCC] line printed after tick k+1 on 7 of 7 such ticks, with tick k's on
    1 of 7 and tick k-1's on 0 of 7; the [QCC] mode there reads R only at k+1. The Startup exit agrees (RK2 r3: qcwnd
    falls to 181 k at DIAG 6.5 s; [QCC] first reads B after DIAG 6.8 s). So tick k takes mode, qrn and m^ from that line."""
    diag, after = [], []          # diag: (t, us | None, {leg: (hand, tx, W | None)}); after[k]: the [QCC] legs printed after DIAG k
    for l in open(r['clog'], errors='replace'):
        if l.startswith('[QCC] '):
            if after:
                legs = {}
                for i, seg in split_legs(l, 'qm').items():
                    legs[i] = (re.match(rf'p{i}:qm=(\w)', seg).group(1), dict(re.findall(r'(q\w+)=([0-9]+)', seg)))
                if not after[-1]:
                    after[-1].append(legs)
            continue
        mt = re.match(r'\[DIAG\] t=([0-9.]+)s', l)
        if not mt:
            continue
        um = re.search(r' us=(\d+) busy', l)
        segs = split_legs(l, 'infl')
        d = {}
        for dm in re.finditer(r'dgq(\d+)\[hand=(\d+) tx=(\d+)', l):
            i = int(dm.group(1)); wm = re.search(r'qcwnd=(\d+)', segs.get(i, ''))
            d[i] = (int(dm.group(2)), int(dm.group(3)), int(wm.group(1)) if wm else None)
        diag.append((float(mt.group(1)), int(um.group(1)) if um else None, d)); after.append([])
    missing = set()
    if diag and all(x[1] is None for x in diag):
        missing.add('us=')
    eps = {}
    legs = sorted({i for x in diag for i in x[2]})
    for i in legs:
        cur, out = None, []
        for k in range(1, len(diag)):
            j = k + QCC_LAG
            src = after[j][0].get(i) if j < len(after) and after[j] else None
            t, us, d = diag[k]
            if src is None or us is None or i not in d or i not in diag[k - 1][2] or not wire.get(i, {}).get('link'):
                continue
            md, q = src
            if 'qrt_us' not in q or 'qrn' not in q:
                missing.add(f'p{i} qrt_us/qrn'); continue
            ph = 'SD' if md in 'SD' else 'BW'
            if md == 'R' or (cur and (int(q['qrn']) != cur['qrn'] or ph != cur['ph'])):
                if cur and cur['n']:
                    out.append(cur)
                cur = None
            if md == 'R':
                continue
            if cur is None:
                cur = dict(qrn=int(q['qrn']), ph=ph, tx=0, cap=0.0, n=0, W=[], mh=[], B=[], t0=None, t1=None, tfirst=None)
            if t < TMIN:
                continue
            hand, tx, W = d[i]
            if W is None:
                missing.add(f'p{i} qcwnd=')
            if cur['t0'] is None:
                cur['t0'], cur['tfirst'] = diag[k - 1][0], t
            cur['tx'] += tx - diag[k - 1][2][i][1]; cur['cap'] += wire[i]['link'] * us / 1e6; cur['n'] += 1; cur['t1'] = t
            cur['W'].append(W if W is not None else float('nan')); cur['mh'].append(int(q['qrt_us'])); cur['B'].append(hand - tx)
        if cur and cur['n']:
            out.append(cur)
        for e in out:
            e['fill'] = e['tx'] / e['cap']; e['def'] = max(0.0, e['cap'] - e['tx']) / wire[i]['link']
            e['m'] = st.median(e['mh']) / 1e3; e['Wm'] = st.median(e['W']); e['Bm'] = st.median(e['B'])
        if out:
            eps[i] = out
    return eps, missing


def med(v):
    return st.median(v) if v else None


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    sel, scheme, note = k_rows(sys.argv[1])
    print(f"EPOCHFILL stage K scheme={scheme} rows={len(sel)} (R4 and B; TMIN={TMIN} s; QCC_LAG={QCC_LAG}){'  ' + note if note else ''}")
    print("NOTE every row on disk is read, a replaced slot at its replacement (-a11); row status (LIVE / VOID) is the ledger's, not read here: "
          "the goodput ratio equals s69_report.py's RATIO69 only when no row is void")
    gp = {}
    viol, sd_low, c8_low, nwit, nbw = [], [], [], 0, 0
    unread = set()
    for r in sorted(sel, key=lambda r: (r['cell'], r['cls'][2], int(r['seed']), int(r['rep']))):
        t = r['drv_text']; cls = r['cls'][2]
        gm = re.search(r'"mean_mbps":([0-9.]+)', t); sm = re.search(r'"mean_s":([0-9.]+)', t)
        if not gm:
            unread.add('drv mean_mbps')
        g = float(gm.group(1)) if gm else None
        secs = float(sm.group(1)) if sm else None
        wire = legs_wire(t)
        if not wire:
            unread.add('drv QDISC cli<i>')
        if any(w['loss'] is None for w in wire.values()):
            unread.add('drv [TRUTH] loss')
        gp.setdefault((r['cell'], cls), []).append(g)
        idle = ' '.join(f"leg{i}_idle={secs - w['busy']:.2f}s" for i, w in sorted(wire.items())) if secs else 'idle=-'
        tag = f"{r['cell']} {cls:2s} ({r['arm']}) s{r['seed']} r{r['rep']} a{r['att']}"
        dm = re.search(r'"dnf":(\d+)', t)
        print(f"ROW {tag} goodput={g if g is not None else '-'} secs={secs if secs else '-'} dnf={dm.group(1) if dm else '-'} {idle}")
        eps, missing = epochs(r, wire)
        unread |= missing
        if not eps:
            print("    no [QCC] epochs" + (" (B: quinn's BBR prints no [QCC])" if cls == 'B' else " (UNREAD: no [QCC] line on a bbr_rs row)"))
            if cls == 'R4':
                unread.add('[QCC] on R4')
            continue
        for i in sorted(eps):
            for e in eps[i]:
                print(f"    leg{i} [{e['t0']:.2f},{e['t1']:.2f}] {e['ph']} qrn={e['qrn']} m^={e['m']:.2f}ms W={e['Wm'] / 1e3:.0f}k "
                      f"B={e['Bm']:.0f} fill={e['fill']:.3f} deficit={e['def']:.2f}s ticks={e['n']} ({e['tfirst']:.2f}..{e['t1']:.2f})")
                if cls == 'R4' and r['cell'] == 'c2-100' and i == 0 and e['ph'] == 'BW':
                    nbw += 1
                if e['fill'] >= FILL_LIM:
                    continue
                rec = f"{tag} leg{i} [{e['t0']:.2f},{e['t1']:.2f}] {e['ph']} fill={e['fill']:.3f} m^={e['m']:.2f}ms B={e['Bm']:.0f}"
                if cls == 'R4' and r['cell'] == 'c2-100' and i == 0 and e['ph'] == 'BW':
                    nwit += 1
                    if not (e['m'] <= MHAT_LIM and e['Bm'] >= B_LIM):
                        viol.append(rec)
                elif cls == 'R4' and r['cell'] == 'c2-100':
                    sd_low.append(rec + ('' if e['m'] <= MHAT_LIM and e['Bm'] >= B_LIM else '  (m^ > 5.5 ms or B < 98)'))
                elif cls == 'R4':
                    c8_low.append(rec + ('' if e['m'] <= MHAT_LIM and e['Bm'] >= B_LIM else '  (m^ > 5.5 ms or B < 98)'))
    print()
    for cell, lo, hi, pred in (("c2-100", 0.979, 0.996, "0.989 (range 0.979-0.996)"), ("c8-100", 0.99, 1.01, "within +-1 %")):
        a, b = [x for x in gp.get((cell, 'R4'), []) if x is not None], [x for x in gp.get((cell, 'B'), []) if x is not None]
        ra = med(a) / med(b) if a and b else None
        rs = f"{ra:.3f}" if ra is not None else '-'
        where = '-' if ra is None else ('inside' if lo <= round(ra, 3) <= hi else 'outside')
        print(f"READ69B K {cell} goodput R4/B median = {rs} (R4 med {med(a) if a else '-'} n={len(a)} range {min(a) if a else '-'}..{max(a) if a else '-'}; "
              f"B med {med(b) if b else '-'} n={len(b)} range {min(b) if b else '-'}..{max(b) if b else '-'}) prediction {pred}: {where}")
    print(f"WITNESS69B K c2-100 R4 leg0 ProbeBw epochs read: {nbw}; with fill < {FILL_LIM}: {nwit}; violating (m^ > {MHAT_LIM} ms or B < {B_LIM}): {len(viol)} -> "
          + ('UNREAD (no c2 R4 leg-0 ProbeBw epoch read)' if not nbw else ('HOLDS' if not viol else 'FAILS')))
    for v in viol:
        print(f"  VIOLATION {v}")
    print(f"REPORTED c2-100 R4 Startup/Drain parts with fill < {FILL_LIM} (outside the witness' scope): {len(sd_low)}")
    for v in sd_low:
        print(f"  {v}")
    print(f"REPORTED c8-100 R4 epochs with fill < {FILL_LIM} (outside the witness' scope): {len(c8_low)}")
    for v in c8_low:
        print(f"  {v}")
    print("READ69B K c8-100 in-order delay R4/B: not read here (s69_report.py RATIO69 k c8-100 inorder_delay_ms R4/B; prediction above 1)")
    print("FIELDS " + ('all read' if not unread else 'UNREAD (no field): ' + ', '.join(sorted(unread))))


if __name__ == '__main__':
    main()
