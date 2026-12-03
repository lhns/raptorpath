import sys, re, glob, os, statistics as st
D = sys.argv[1]
def gi(p, s, d=None):
    m = re.search(p, s) if s else None
    return int(m.group(1)) if m else d
rows = []
for f in sorted(glob.glob(os.path.join(D, "*-c.log"))):
    b = os.path.basename(f)
    m = re.match(r"(c\d)-100@def-([A-Z0-9]+)-s(\d+)-r(\d+)", b)
    cell, seat, seed, rep = m.groups()
    cl = open(f, errors="replace").read().splitlines()
    sl = open(f[:-6] + "-s.log", errors="replace").read().splitlines()
    dg = [l for l in cl if l.startswith("[DIAG] t=")][-1]
    src, cod, _ = map(int, re.search(r"cum=(\d+)/(\d+)/(\d+)", dg).groups())
    retx = gi(r" retx=(\d+)", dg); sweeps = gi(r"sweeps=(\d+)", dg)
    taper = gi(r" taper=(\d+)", dg); pslot = gi(r" pslot=(\d+)", dg, 0)
    hands = [int(x) for x in re.findall(r"dgq\d\[hand=(\d+)", dg)]
    c8s = [l for l in cl if l.startswith("[C8CONV-S]")]
    sps = [int(x) for x in re.findall(r"p\d:sp=(\d+)", c8s[-1])] if c8s else []
    rd = [l for l in sl if l.startswith("[RDIAG]")]
    bfs = [gi(r"below_floor=(\d+)", l) for l in rd]
    rfa = [l for l in sl if l.startswith("[RFA]")]
    rf = max(rfa, key=lambda l: gi(r"src_n=(\d+)", l)) if rfa else ""
    c8r = [l for l in sl if l.startswith("[C8CONV-R]")]
    dups = [int(x) for x in re.findall(r"\bdup=(\d+)", c8r[-1])] if c8r else []
    fsts = [int(x) for x in re.findall(r"\bfst=(\d+)", c8r[-1])] if c8r else []
    rtts = re.findall(r"p(\d):infl=.*?rtt=(\d+)/", dg)
    rows.append(dict(cell=cell, seat=seat, seed=seed, rep=rep, src=src, cod=cod, retx=retx, sweeps=sweeps,
        taper=taper, pslot=pslot, hands=hands, sps=sps, bf=max(bfs) if bfs else None, bf_mono=all(a <= b for a, b in zip(bfs, bfs[1:])),
        fc=gi(r"fill_coded=(\d+)", rf), fs=gi(r"fill_src=(\d+)", rf), ds=gi(r"dup_src=(\d+)", rf), pre=gi(r"preempt_src=(\d+)", rf),
        repn=gi(r"rep_n=(\d+)", rf), red=gi(r"rep_redundant=(\d+)", rf), srcn=gi(r"src_n=(\d+)", rf), dups=dups, fsts=fsts))
for cell in ("c2", "c8"):
    for seat in ("B0", "S1", "S2"):
        R = [r for r in rows if r["cell"] == cell and r["seat"] == seat]
        if not R: continue
        print(f"== {cell} {seat} n={len(R)}")
        for r in R:
            nonsrc = [h - s for h, s in zip(r["hands"], r["sps"])] if r["sps"] else []
            print(f" s{r['seed']}r{r['rep']} bf={r['bf']} mono={r['bf_mono']} cod={r['cod']} taper={r['taper']} retx={r['retx']} sweeps={r['sweeps']} pslot={r['pslot']}"
                  f" repn={r['repn']} red={r['red']} fc={r['fc']} fs={r['fs']} ds={r['ds']} pre={r['pre']} c8dup={r['dups']} hand={r['hands']} sp={r['sps']} nonsrc={nonsrc}"
                  f" bf-retx-sweep={r['bf']-r['retx']-r['sweeps']} bf/cod={r['bf']/max(1,r['cod']):.3f} red/repn={(r['red'] or 0)/max(1,r['repn'] or 1):.3f}")
        md = lambda k: st.median([r[k] for r in R if r[k] is not None])
        print(f" MED bf={md('bf')} cod={md('cod')} taper={md('taper')} retx={md('retx')} repn={md('repn')} red={md('red')} fc={md('fc')} ds={md('ds')}"
              f" bf/cod={st.median([r['bf']/max(1,r['cod']) for r in R]):.3f} (bf-retx)/cod={st.median([(r['bf']-r['retx'])/max(1,r['cod']) for r in R]):.3f}"
              f" bf/(taper+retx)={st.median([r['bf']/max(1,r['taper']+r['retx']) for r in R]):.3f}")
