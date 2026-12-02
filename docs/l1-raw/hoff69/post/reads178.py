"""Post-data (plan 69b, reg-handoff-gate section 17.8, first table): the readings registered before any row.
Written AFTER A FIRST LOOK at the 69b rows (2026-12-02): section 17.8 names a committed post script for each reading;
none existed when the rows were read, so this one was written afterwards. It reads only what the table names, with
the method of the scripts the predictions came from (docs/derivations/rate-overprovision-fix/lr_read.py, margin.py,
sa_read.py). Reported only; decides nothing.
Run: python -I reads178.py <69b l/ stage dir> <69b a/ stage dir>   (each holds diag-ld/, extracted)

Stage L (B and G), per row, from the client log:
- pslot: `pslot=` of the last [DIAG] line (the cumulative proactive-slot count, margin.py's reading).
- debt max / rr p50: over every [SPAN] line (lr_read.py).
- cod per source: cum=src/cod/.. of the last [DIAG] line.
- margin per firing gap report: (cod - pslot) / mpr[rep=] of the last [DIAG] line; resends per report: retx= / rep.
  Predictions (repair-debt-accounting.md 7.1): pslot 0; debt max < 0.5; cod per source 0.019-0.028; margin per
  report >= 0.85; resends per report 0.9-1.1; rr p50 0.40-0.50.
Stage A (B and Z; G printed beside), per cell and arm:
- winning term: share of [SPAN] ticks at t >= 2 s whose anchor winner (rlaw=a:<winner>/<bound>) is `mass`
  (sa_read.py, whose cut gives VM batch 1's 0.74 and 0.83). Prediction: 0.65-0.85 at c2, 0.75-0.90 at c8. The share
  over all ticks (no t cut) is printed beside it.
- sigma^2 of the loss-burst model: no such field in these logs -> UNREAD (no field).
- resends per hole = retx / [SUCC] det; decode share of closed holes = [SUCC] rep_n / det (last [SUCC] line of the
  server log; sa_read.py's "holes closed by repair"). Prediction: about 0.97 resends per hole and about 85 % closed by
  decode at c2 Auto (adr50-split-choice.md)."""
import glob, os, re, statistics as st, sys
from collections import Counter

NAME = re.compile(r'^(c\w+-\d+)@def-([A-Z0-9]+)-s(\d+)-r(\d+)-a(\d+)-c\.log$')


def kv(line, k):
    m = re.search(r'(?:^|\s|\[)' + re.escape(k) + r'=([^\s\]]+)', line)
    return m.group(1) if m else None


def rows(stage):
    d = os.path.join(stage, 'diag-ld')
    if not os.path.isdir(d):
        sys.exit(f"reads178: refusing {stage}: no diag-ld/ folder")
    out = []
    for c in sorted(glob.glob(os.path.join(d, '*-c.log'))):
        m = NAME.match(os.path.basename(c))
        if m:
            out.append((m.group(1), m.group(2), f"s{m.group(3)} r{m.group(4)} a{m.group(5)}", c, c[:-6] + '-s.log'))
    if not out:
        sys.exit(f"reads178: refusing {stage}: no row logs")
    return out


def last_diag(c):
    last = None
    for line in open(c, errors='replace'):
        if line.startswith('[DIAG]') and ' cum=' in line:
            last = line
    return last


def last_of(path, tag):
    last = None
    for line in open(path, errors='replace'):
        if line.startswith(tag):
            last = line
    return last


def stage_l(stage):
    print(f"STAGE L {stage}")
    res = {}
    for cell, arm, rid, c, _ in rows(stage):
        debt, rr = [], []
        for line in open(c, errors='replace'):
            if line.startswith('[SPAN]'):
                debt.append(float(kv(line, 'debt'))); rr.append(float(kv(line, 'rr')))
        last = last_diag(c)
        src, cod = map(int, kv(last, 'cum').split('/')[:2])
        ps = kv(last, 'pslot'); ps = int(ps) if ps is not None else None
        rep = int(re.search(r'mpr\[rep=(\d+)', last).group(1)); retx = int(kv(last, 'retx'))
        r = dict(pslot=ps, debt_max=max(debt), rr50=st.median(rr), cod_src=cod / src,
                 margin=(cod - (ps or 0)) / rep if rep else float('nan'), resend=retx / rep if rep else float('nan'))
        res.setdefault(arm, []).append(r)
        print(f"ROW L {cell} {arm} {rid}: src={src} cod={cod} pslot={ps} debt_max={r['debt_max']:.2f} rr_p50={r['rr50']:.3f} "
              f"cod/src={r['cod_src']:.4f} rep={rep} retx={retx} margin/report={r['margin']:.3f} resends/report={r['resend']:.3f}")
    preds = (("pslot", lambda v: v == 0, "= 0"), ("debt_max", lambda v: v < 0.5, "< 0.5"),
             ("cod_src", lambda v: 0.019 <= v <= 0.028, "in 0.019-0.028"), ("margin", lambda v: v >= 0.85, ">= 0.85"),
             ("resend", lambda v: 0.9 <= v <= 1.1, "in 0.9-1.1"), ("rr50", lambda v: 0.40 <= v <= 0.50, "in 0.40-0.50"))
    for arm, R in sorted(res.items()):
        for k, ok, txt in preds:
            v = [r[k] for r in R if r[k] is not None]
            hold = sum(1 for x in v if ok(x))
            print(f"READ178 L {arm} {k}: med={st.median(v):.4g} range={min(v):.4g}..{max(v):.4g} "
                  f"rows holding '{txt}': {hold}/{len(v)}" + ("" if len(v) == len(R) else f" ({len(R) - len(v)} UNREAD)"))


def stage_a(stage):
    print(f"STAGE A {stage}")
    res = {}
    for cell, arm, rid, c, s in rows(stage):
        J, Jall = Counter(), Counter()
        for line in open(c, errors='replace'):
            if line.startswith('[SPAN]') and 'rlaw=' in line:
                w = kv(line, 'rlaw').split(',')[0][2:].split('/')[0]
                Jall[w] += 1
                if float(kv(line, 't').rstrip('s')) >= 2.0:
                    J[w] += 1
        last = last_diag(c)
        retx = int(kv(last, 'retx'))
        succ = last_of(s, '[SUCC]')
        det = int(kv(succ, 'det')) if succ else 0
        repn = int(kv(succ, 'rep_n')) if succ else 0
        n = sum(J.values())
        r = dict(mass=J['mass'] / n if n else None, ticks=n, mall=Jall['mass'], nall=sum(Jall.values()), rph=retx / det if det else None, dec=repn / det if det else None)
        res.setdefault((cell, arm), []).append(r)
        ms = f"{r['mass']:.3f}" if r['mass'] is not None else "-"
        print(f"ROW A {cell} {arm} {rid}: rlaw ticks(t>=2s)={n} mass share={ms} "
              + ' '.join(f"{k}={v / n:.3f}" for k, v in sorted(J.items()))
              + f" | retx={retx} holes={det} closed by decode={repn} resends/hole={r['rph']:.3f} decode share={r['dec']:.3f}")
    band = {"c2-100": (0.65, 0.85), "c8-100": (0.75, 0.90)}
    for (cell, arm), R in sorted(res.items()):
        v = [r['mass'] for r in R if r['mass'] is not None]
        lo, hi = band[cell]
        if v:
            pooled = sum(r['mass'] * r['ticks'] for r in R if r['mass'] is not None) / sum(r['ticks'] for r in R)
            tag = "" if arm in ("B", "Z") else " (not in the prediction)"
            pall = sum(r['mall'] for r in R) / sum(r['nall'] for r in R)
            print(f"READ178 A {cell} {arm} mass share (t >= 2 s): pooled={pooled:.3f} row med={st.median(v):.3f} range={min(v):.3f}..{max(v):.3f} "
                  f"band {lo}-{hi}: pooled {'inside' if lo <= pooled <= hi else 'outside'}{tag}; all ticks pooled={pall:.3f}")
        else:
            print(f"READ178 A {cell} {arm} mass share: UNREAD (no rlaw= ticks)")
        print(f"READ178 A {cell} {arm} sigma^2: UNREAD (no field)")
        rph = [r['rph'] for r in R if r['rph'] is not None]; dec = [r['dec'] for r in R if r['dec'] is not None]
        print(f"READ178 A {cell} {arm} resends/hole med={st.median(rph):.3f} range={min(rph):.3f}..{max(rph):.3f}; "
              f"decode share med={st.median(dec):.3f} range={min(dec):.3f}..{max(dec):.3f}"
              + (" (prediction at c2: about 0.97 and about 0.85)" if cell == "c2-100" else ""))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    stage_l(sys.argv[1])
    stage_a(sys.argv[2])
