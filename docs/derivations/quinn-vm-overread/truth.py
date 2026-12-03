# quinn-vm-overread (review script): per late c8/c2 row, netem config and [TRUTH] drops, joined with rows.jsonl.
# usage: python -I truth.py <docs/l1-raw> rows.jsonl <archive> ... > truth.json
# per late c8/c2 row: netem config, seeds, drops vs GE expectation; joined with rows.jsonl
import sys, tarfile, re, json, os, glob
ANSI = re.compile(r"\x1b\[[0-9;]*m")
root, rowsf = sys.argv[1], sys.argv[2]
R = {}
for l in open(rowsf):
    r = json.loads(l); R[(r["src"], r["cell"], r["store"], r["arm"], r["seed"], r["rep"], r["att"])] = r
NAME = re.compile(r"^(c\w+?-\d+)(?:@(\w+))?-(.+)-s(\d+)-r(\d+)-a(\d+)-drv\.out$")
QD = re.compile(r"QDISC (cli|srv)(\d+): qdisc netem \S+ root refcnt \d+ (.*?)\s+Sent (\d+) bytes (\d+) pkt \(dropped (\d+)")
TR = re.compile(r"\[TRUTH\] leg=(\d+) .*?egress_dgrams=(\d+) egress_skbs=(\d+) gso=([\d.]+) netem_sent_dgrams=(\d+) netem_dropped_skbs=(\d+)")
out = []
for a in sys.argv[3:]:
    with tarfile.open(os.path.join(root, a), "r:gz") as tf:
        for m in tf.getmembers():
            b = os.path.basename(m.name); mm = NAME.match(b)
            if not mm or not m.isfile(): continue
            cell, store, arm, seed, rep, att = mm.groups()
            if cell not in ("c8-100", "c2-100"): continue
            src = a.replace("\\", "/") + ":" + os.path.dirname(m.name)
            r = R.get((src, cell, store, arm, seed, int(rep), int(att)))
            d = ANSI.sub("", tf.extractfile(m).read().decode("utf-8", "replace"))
            rec = dict(src=src, cell=cell, arm=arm, seed=seed, rep=int(rep), inrows=r is not None)
            for side, leg, cfg, by, pk, dr in QD.findall(d):
                rec[f"{side}{leg}"] = dict(cfg=cfg, pkt=int(pk), drop=int(dr))
            for leg, ed, es, gso, ns, nd in TR.findall(d):
                rec[f"t{leg}"] = dict(ed=int(ed), es=int(es), gso=float(gso), ns=int(ns), nd=int(nd))
            if r:
                for k in ("w0", "q0", "C0", "marks0", "io", "mbps", "last", "w1", "occbind"): rec[k] = r.get(k)
            out.append(rec)
json.dump(out, sys.stdout)
