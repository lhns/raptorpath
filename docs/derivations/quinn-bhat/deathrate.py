"""quinn-bhat: what the ProbeRtt window w does to the leg-death chain of leg-liveness.md section 2.3.
S(n) = (1 - q)^(n - 1), n = w + 2 m: the loss run must cover the w datagrams in flight and the PTO pairs up to the
client's death (m = 7 pairs at 11.7 s, the 12 s class; leg-liveness closed.py). Deaths per 10 s mark = a * S(n),
a = 0.16-0.28 loss-run starts per mark (the s209/s221 trace band, leg-liveness section 2.3; it grows with the datagrams
sent at the floor, so a larger w raises a in proportion at most, which is noted, not modelled).
w per source:  sim on main = floor(0.75 s m)/1254 with b_hat = s / 1 ms (floorfit.out: 4.5-6.1 datagrams);
               b_hat at the link (c8 leg 0, 98 Mbit/s carried, m = 6-8 ms) = 0.75 * 12.25e6 * m / 1254;
               VM 69b/70a modal ProbeRtt dips (vmfloor-*.out): 0.75 * (342..973) datagrams in flight at the dip.
Usage: python -I deathrate.py"""
q_sim = 1 / 6.3          # sim chain: per-datagram GE, mean run 6.3 (sim_full_store.rs:54)
q_vm = 0.5               # netem-like: run of about 2 skbs (leg-liveness section 3.2)
m = 7                    # PTO pairs to the client's death, 12 s class
marks_r2 = 4612          # round 2 static W <= 448 marks (leg-liveness section 2.3), 40 halvings observed
S = lambda w, q: (1 - q) ** (w + 2 * m - 1)
rows = [("sim on main, b_hat = s/1 ms", [4, 5, 6])]
rows.append(("sim with b_hat at the link", [int(0.75 * 12.25e6 * mm / 1e3 / 1254) for mm in (6, 7, 8)]))
rows.append(("VM 69b/70a ProbeRtt dips", [int(0.75 * d) for d in (342, 506, 973)]))
print(f"{'source':<30} {'w (dgrams)':<16} {'S at q=1/6.3':<26} {'deaths in 4612 marks (a=0.16-0.28)':<36} S at q=0.5")
for name, ws in rows:
    ss = [S(w, q_sim) for w in ws]
    d = (0.16 * min(ss) * marks_r2, 0.28 * max(ss) * marks_r2)
    sv = [S(w, q_vm) for w in ws]
    print(f"{name:<30} {str(ws):<16} {min(ss):.1e}..{max(ss):.1e}{'':<8} {d[0]:.2g}..{d[1]:.2g}{'':<24} {min(sv):.1e}..{max(sv):.1e}")
