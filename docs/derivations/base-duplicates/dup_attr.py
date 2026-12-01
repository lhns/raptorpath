"""Attribute receiver duplicates on stored diag-ld logs (no new measurement).

Usage: python3 -I dup_attr.py <diag-ld dir> [arm-prefix ...]
Reads per row the LAST line of each cumulative gauge:
  receiver (-s.log): [C8CONV-R] dup= (per arrival leg), [RFA], [SUCC], [RDIAG] below_floor
  sender   (-c.log): [DIAG] cum=N/cod/ack and retx=, [FCAUSE] n=, [SNAPV] pt_st/tt_st
Identities (receiver-side, rho = 1, nothing abandoned):
  dup        = dup_src + preempt_src + res_g            (two views of one event, gauge residual)
  extra_src  = src_n - (N - fill_coded) = dup_src + preempt_src + bf_src   (every redundant source arrival)
  bf_coded   = below_floor - bf_src
Sender balance (copies sent vs where they can land):
  fires = rtx_n + dup_src + preempt_src + bf_src + res_s   (res_s holds wire-lost copies, late originals inside
          the dup classes, and rtx_n's lower-bound slack)
N is the transfer's full source count (the max over the arm's rows), because the sender's
last [DIAG] tick can predate the end of a row.
"""
import sys, os, re, glob, statistics as st

def gi(p, s):
    m = re.search(p, s)
    return int(m.group(1)) if m else None

def last(lines, tag):
    xs = [l for l in lines if l.startswith(tag)]
    return xs[-1] if xs else ""

def row(c):
    cl = open(c, errors="replace").read().splitlines()
    sl = open(c[:-6] + "-s.log", errors="replace").read().splitlines()
    dg = [l for l in cl if l.startswith("[DIAG] t=")][-1]
    n_tick, cod, _ = map(int, re.search(r"cum=(\d+)/(\d+)/(\d+)", dg).groups())
    rf = max((l for l in sl if l.startswith("[RFA]")), key=lambda l: gi(r"src_n=(\d+)", l))
    cr = last(sl, "[C8CONV-R]")
    sc = last(sl, "[SUCC]")
    sn = last(cl, "[SNAPV]")
    r = dict(
        n_tick=n_tick, cod=cod,
        dup=sum(int(x) for x in re.findall(r"\bdup=(\d+)", cr)),
        ds=gi(r"dup_src=(\d+)", rf), pre=gi(r"preempt_src=(\d+)", rf), fc=gi(r"fill_coded=(\d+)", rf),
        src_n=gi(r"src_n=(\d+)", rf), rep_n=gi(r" rep_n=(\d+)", rf), rred=gi(r"rep_redundant=(\d+)", rf),
        rtx=gi(r"rtx_n=(\d+)", sc) or 0,
        bf=max(gi(r"below_floor=(\d+)", l) for l in sl if l.startswith("[RDIAG]")),
        fires=gi(r" n=(\d+)", last(cl, "[FCAUSE]")) or 0,
        stale=sum(int(x) for x in re.findall(r"(?:pt|tt)_st=(\d+)", sn)),
    )
    return r

def main():
    d = sys.argv[1]
    arms = sys.argv[2:] or sorted({re.sub(r"-s\d+-r\d+-a\d+-c\.log$", "", os.path.basename(f)) for f in glob.glob(os.path.join(d, "*-c.log"))})
    for arm in arms:
        files = sorted(glob.glob(os.path.join(d, arm + "-s*-c.log")))
        R = [(os.path.basename(f)[len(arm) + 1:-9], row(f)) for f in files]
        if not R:
            continue
        N = max(r["n_tick"] for _, r in R)
        print(f"== {arm}  rows={len(R)}  N={N}")
        print("   row      dup =   pre +   ds + res_g | extra_src =    ds +   pre + bf_src | bf_cod |  fires =    rtx +    ds +   pre + bf_src + res_s | cod rep_n fc+rred | pre/fc stale")
        for name, r in R:
            extra = r["src_n"] - (N - r["fc"])
            bsrc = extra - r["ds"] - r["pre"]
            res_g = r["dup"] - r["ds"] - r["pre"]
            res_s = r["fires"] - r["rtx"] - r["ds"] - r["pre"] - bsrc
            r.update(extra=extra, bsrc=bsrc, res_g=res_g, res_s=res_s)
            print(f"   {name:8s} {r['dup']:5d} = {r['pre']:5d} + {r['ds']:4d} + {res_g:5d} | {extra:9d} = {r['ds']:5d} + {r['pre']:5d} + {bsrc:6d} | {r['bf']-bsrc:6d} | {r['fires']:6d} = {r['rtx']:6d} + {r['ds']:5d} + {r['pre']:5d} + {bsrc:6d} + {res_s:5d} | {r['cod']:4d} {r['rep_n']:5d} {r['fc']+r['rred']:5d} | {r['pre']/max(1,r['fc']):.3f} {r['stale']:5d}")
        k = lambda f: [r[f] for _, r in R]
        mean = lambda f: st.mean(k(f))
        print(f"   mean     {mean('dup'):5.0f} = {mean('pre'):5.0f} + {mean('ds'):4.0f} + {mean('res_g'):5.0f} | {mean('extra'):9.0f} = {mean('ds'):5.0f} + {mean('pre'):5.0f} + {mean('bsrc'):6.0f} |        | {mean('fires'):6.0f} = {mean('rtx'):6.0f} + ... + {mean('res_s'):5.0f}")
        print(f"   dup range {min(k('dup'))}-{max(k('dup'))}; pre share of dup {sum(k('pre'))/max(1,sum(k('dup'))):.3f}; pre/fc {min(r['pre']/max(1,r['fc']) for _, r in R):.3f}-{max(r['pre']/max(1,r['fc']) for _, r in R):.3f}")

if __name__ == "__main__":
    main()
