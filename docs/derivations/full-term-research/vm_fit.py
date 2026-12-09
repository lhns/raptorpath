"""Step 2 (a): which sigma^2 fits the VM knee. Reads the vm-knee session's KNMEDIAN lines (score.txt per stage) and
evaluates paper 4.4's hole-wait model (s_vm_knee's port of knee_read.py) at sigma^2 = 2.90 * g^alpha.
usage: python vm_fit.py <run dir with kr/ ka/ ad/ score.txt> <tools/l1 dir holding s_vm_knee.py>"""
import math, re, sys
sys.path.insert(0, sys.argv[2])
import s_vm_knee as sk

def meds(path):
    out = {}
    for ln in open(path, errors="replace"):
        if ln.startswith("KNMEDIAN "):
            d = dict(re.findall(r"(\w+)=([^\s]+)", ln))
            out[d["arm"]] = {k: (float(v) if re.fullmatch(r"-?[0-9.]+", v) else v) for k, v in d.items()}
    return out

def fit(stage, D, delta):
    m = meds(f"{sys.argv[1]}/{stage}/score.txt")
    unc = m["rN"]; caps = [a for a in m if a != "rN"]
    inp = {"d_inf": unc["inorder_ms"], "W": unc["W"], "srtt": unc["srtt_ms"], "x_src": unc["x_src"]}
    eps, g = unc["loss"], unc["gso"]
    print(f"== {stage}: eps={eps} g={g} W={inp['W']} srtt={inp['srtt']} x_src={inp['x_src']} d_inf={inp['d_inf']} (D={D}, delta={delta})")
    print("   measured: " + " ".join(f"{m[a]['r']:.3f}:{m[a]['inorder_ms']:.1f}" for a in caps))
    rows = []
    for alpha in [0, 0.25, 0.5, 0.75, 1.0, 1.25, 1.5]:
        s2 = 2.90 * g ** alpha
        errs = [sk.hole_delay(m[a]["r"], inp, eps, s2) - m[a]["inorder_ms"] for a in caps]
        rms = math.sqrt(sum(e * e for e in errs) / len(errs)); bias = sum(errs) / len(errs)
        rstar = sk.derived_rate(inp, D, delta, eps, s2)
        gr = (1 + D * unc["r"]) / (1 + D * rstar) if rstar is not None else None
        r90 = next((i / 1000 for i in range(1, 1000) if sk.pfec(i / 1000, inp["W"], eps, s2) >= 0.9), None)
        rows.append((rms, alpha))
        print(f"   alpha={alpha:4.2f} sig2={s2:6.2f} rms={rms:5.2f}ms bias={bias:+5.2f} r90={r90} r*={rstar} G(r*)/G(unc)={gr and round(gr,4)} errs=" + " ".join(f"{e:+.1f}" for e in errs))
    print(f"   best alpha {min(rows)[1]} (rms {min(rows)[0]:.2f} ms)")
    return m

kr = fit("kr", 1.05, 50.0)
ka = fit("ka", 1.02, 0.5)
