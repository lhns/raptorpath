import glob, os, re, sys
from collections import Counter
Q = re.compile(r"^\[QBBR\] t_us=(\d+) path=(\d+) ")
DIAG = re.compile(r"^\[DIAG\] t=([\d.]+)s ")
def LEG(i): return re.compile(r" p%d:infl=\d+/.*?wrtt=(\d+)/.*?qcwnd=(\d+) qce=(\d+) qlp=(\d+)/(\d+)" % i)
C8 = re.compile(r"\[C8CONV-S\].*?p0:sp=(\d+).*?p1:sp=(\d+)")
def num(line, key):
    i = line.index(key) + len(key); j = i
    while j < len(line) and line[j].isdigit(): j += 1
    return int(line[i:j])
for d in sys.argv[1:]:
  for f in sorted(glob.glob(os.path.join(d, "*-all.log"))):
    rec = Counter(); cw = []; rw = []
    q = {0: [], 1: []}; wr = {0: [], 1: []}; sp = []; last_t = 0; good = []; client = False
    for x in open(f, encoding="utf-8", errors="replace"):
        m = Q.match(x)
        if m and int(m.group(2)) == 0:
            mode = re.search(r"mode: (\w+)", x).group(1)
            if mode == "Startup": continue
            rs = re.search(r"recovery_state: (\w+)", x).group(1); rec[rs] += 1
            if mode == "ProbeBw":
                cw.append(num(x, " cwnd: ")); rw.append(num(x, "recovery_window: "))
            continue
        dm = DIAG.match(x)
        if dm:
            c = re.search(r" cum=(\d+)", x); client = bool(c) and int(c.group(1)) > 100
            if not client: continue
            t = float(dm.group(1)); last_t = t
            g = re.search(r" good=([\d.]+)Mbit", x)
            if g and t >= 15: good.append(float(g.group(1)))
            for i in (0, 1):
                p = LEG(i).search(x)
                if p and t >= 6: q[i].append(int(p.group(2))); wr[i].append(int(p.group(1)))
        cm = C8.search(x)
        if cm and client: sp.append((last_t, int(cm.group(1)), int(cm.group(2))))
    med = lambda a: sorted(a)[len(a)//2] if a else None
    late = [s for s in sp if s[0] >= 15]
    share = None
    if len(late) > 2:
        d0 = late[-1][1] - late[0][1]; d1 = late[-1][2] - late[0][2]; share = d1 / max(d0 + d1, 1)
    print(os.path.basename(f)[:26], "| QBBR recovery states", dict(rec), "| raw cwnd med", med(cw), "recovery_window med", med(rw),
          "| DIAG qcwnd med leg0", med(q[0]), "p10", sorted(q[0])[len(q[0])//10] if q[0] else None, "leg1", med(q[1]),
          "| wrtt med", med(wr[0]), med(wr[1]), "| last t", last_t, "| slow share LATE", None if share is None else round(share, 4), "| mean good LATE", round(sum(good)/max(len(good),1), 1))
