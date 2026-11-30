"""Identity check for the R7'/R8 wiring (results-r8.md): B'' (rev5) at OV-long-c, T = 0.4 is unchanged by it.

    python check_ident_r8.py emit OUT.json SEED     # run one seed of the stored B'' row with this tree's code (works on the base commit too)
    python check_ident_r8.py compare BASE.json NEW.json

compare: every key of the base run equal in the new run (the rev4 block included, key by key; only wall time and keys the new code adds may differ).
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)


def emit(out, seed):
    import confirm3e as C
    import confirm_rev5 as R5
    job = R5.bpp_job(R5.LOW, ("lt", 0.4, 0.0), 6)
    r = C.run_job(job, seed)
    r.pop("_trace", None)
    with open(out, "w") as f:
        json.dump(dict(fp=job.fp, seed=seed, run=r), f)
    print("emitted", job.fp, seed)


def diff(a, b, path=""):
    bad = []
    if isinstance(a, dict) and isinstance(b, dict):
        for k in a:
            if path == "" and k == "wall_s":
                continue
            if k not in b:
                bad.append(path + "/" + k + " missing")
            else:
                bad += diff(a[k], b[k], path + "/" + k)
        return bad
    return [] if a == b or (a != a and b != b) else [path]          # NaN == NaN (an empty readout stored as NaN)


def compare(pa, pb):
    a, b = json.load(open(pa)), json.load(open(pb))
    bad = ([] if a["fp"] == b["fp"] else ["fingerprint"]) + diff(a["run"], b["run"])
    added = sorted(set(b["run"].get("rev4", {})) - set(a["run"].get("rev4", {})))
    print("fingerprint %s; keys compared %d; differing: %s; rev4 keys added by the new code: %s" % (
        a["fp"], len(a["run"]), bad or "none", added))
    return 1 if bad else 0


if __name__ == "__main__":
    if sys.argv[1] == "emit":
        emit(sys.argv[2], int(sys.argv[3]))
    else:
        sys.exit(compare(sys.argv[2], sys.argv[3]))
