"""The three debt accountings on a synthetic event sequence (repair-debt-accounting.md §5).
usage: python -I debt_fixture.py
Events: n sources at rate r; a cumulative ack advance every m sources acknowledges those m.
'code' = f5b86db9 (emit_source.rs:748-752, sender_phases.rs:1332-1333; report site unused here),
'S' = bank with cap max(r*W, 1) and no subtraction, 'U' = S without cap plus the taper refund
r*(1-q)^(j+1) at the ack (no floor). W = live window = sources sent and not yet acked, plus keep."""
def run(rule, n, r, m, q=0.51, keep=17, paths=1):
    D = 0.0; emitted = 0; unacked = []   # (seq, j) with j = sources sent after seq so far
    for s in range(n):
        for i in range(len(unacked)): unacked[i][1] += 1
        unacked.append([s, 0])
        W = len(unacked) + keep
        if rule == 'S': D = min(D + r, max(r * W, 1.0))
        else: D += r
        while D >= 1.0 and W > 0:
            D -= 1.0; emitted += 1
        if (s + 1) % m == 0:          # ack advance for the m oldest (all unacked here); path count does not enter
            acked = unacked; unacked = []
            if rule == 'code': D = max(0.0, D - len(acked) * r)
            elif rule == 'U': D -= sum(r * (1 - q) ** (j + 1) for _, j in acked)
    return emitted
for (n, r) in ((2000, 0.437),):
    for m in (1, 3, 10):
        print(f"n {n} r {r} m {m}: code {run('code', n, r, m)}  S {run('S', n, r, m)}  U(q=0.51) {run('U', n, r, m)}"
              f"   [closed forms: code n/m*floor(m r) = {n//m*int(m*r)}, S floor(n r) = {int(n*r)}]")
# the step in r at m = 3 (the +-2 % gate is red today)
for r in (0.33 * 0.98, 0.33, 0.33 * 1.02, 0.3334 * 1.0):
    print(f"m 3 r {r:.4f}: code {run('code', 3000, r, 3)}  S {run('S', 3000, r, 3)}")
