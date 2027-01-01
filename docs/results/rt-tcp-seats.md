# The Realtime held-TCP cost, seat by seat (VM1, 2027-01-01)

Registration: `reg-rt-tcp.md` (frozen 2027-01-01T14:51:06Z with addendum section 11, before any scored row; kit sha256
`578c5387828b78e2eaa9b6db941a492841f88f00ebffc8ba56dc31a207d8f2ab`). Scored with `rttscore.py` of the frozen kit, verbatim output in
the evidence archive (`release/rt-tcp-seats/rttscore.txt`). Session S2 (S1 stopped at its smoke gate on a witness defect, nothing
scored; the fix is the addendum). Start 14:52Z, driver done 19:17Z, `CHAIN-DONE`. Raw data: `raptorpath-evidence/release/rt-tcp-seats/`
(`run/` every row's iperf.json, counters, ss, ping, content and unfiltered client/server logs; `session/` builds, shas, chain log).

This is a seat map: it says which dial holds the cost. It merges nothing and proposes no mechanism.

## Arms and witness

V = v0.2.0 `abd0f670`, sha256 `c7a83ef0ed87...b072e`; M = the 0.3.0 candidate `df7ca01e`, sha256 `1e9e5c273ac2...cdd4a7`; L, H, LH = M with
`delivery_price = inf`, `order_hold_s = inf`, both (config only). Both shas read from `session/bin.sha` and equal the registered ones.
87 rows (5 smoke, 70 U2, 12 U1): **0 VOID, 0 unwitnessed** (ledger: 87 of 87 WIT; `DRIVER-DONE all passes: U2 14, U1 6; 0 scored rows VOID`).
Rig: forwarded sender, 120 s rows, held `--fq-rate`, S links, content 600 pps, `--diag 1`. n = 14 per arm (U2), 6 per arm (U1).

Bands: the registered sd_up 0.0649, the session's pooled within-arm sd 0.0697 (M's own sd 0.134 is the widest); the wider-of rule gives
sd 0.0697 and a band of **0.0541 at n = 14, above the 0.0513 rail** (the registered 0.0504 assumed sd 0.0649). So M - V and the dial contrasts
read by their own inequality (REPRODUCED, SEAT SHOWN need only that), while LH - V (a bounded reading) needs band <= rail and reads UNRESOLVED.

## Verdict table (U2, held 18 Mbit/s, Delta ln goodput, 95 % band 0.0541)

| arm | goodput (Mbit/s, geometric mean) | sd ln | contrast | Delta ln gp | reading (frozen rule) |
|---|---|---|---|---|---|
| V | 17.44 | 0.010 | | | |
| M | 11.83 | 0.134 | M - V | **-0.3882** | **REPRODUCED** (the soak's 70 % against 99 % is there on the forwarded rig) |
| L (lambda = inf) | 14.91 | 0.066 | L - M | **+0.2309** | **SEAT SHOWN** (share 0.59 of the cost) |
| H (H = inf) | 15.72 | 0.040 | H - M | **+0.2841** | **SEAT SHOWN** (share 0.73) |
| LH (both) | 17.16 | 0.015 | LH - M | **+0.3719** | **SEAT SHOWN** (share 0.96) |
| | | | LH - V | -0.0163 | **UNRESOLVED** (point inside the rail, band 0.0541 above it) |

Interaction (LH - H) - (L - M) = -0.143 +- 0.075 (reported): the two shares sum to 1.32, so the dials overlap; removing either alone restores
59-73 % of the loss, removing both restores 96 %. Read: the cost is not the sum of two independent terms; either dial's removal takes out most of it.
The residual (everything else 0.2 -> 0.3 changed, at these dials) is -0.016, inside the rail, not resolved against the band.

U1 (held 9 Mbit/s, V and M, n = 6, band 0.0835): V 8.95, M 7.31 Mbit/s, M - V **-0.2030: M below V beyond band** (the paced flow loses below
capacity too; the loss does not need a load near capacity).

## Gauges per arm (per-row means over witnessed U2 rows)

| gauge | V | M | L | H | LH | Spearman with goodput |
|---|---|---|---|---|---|---|
| goodput (Mbit/s) | 17.44 | 11.93 | 14.94 | 15.73 | 17.17 | 1.00 |
| gave_up (tunnel seqs) | 0 | 725 | 0 | 1090 | 0 | -0.45 |
| content lost | 0 | 21.3 | 0 | 21.4 | 0 | -0.45 |
| content reorder | 0 | 9 026 | 16 665 | 3.1 | 0 | -0.87 |
| receiver PAWS discards | 0 | 748 | 911 | 0.5 | 0 | -0.87 |
| sender PAWS-dropped ACKs | 0 | 20 614 | 54 206 | 45 | 0 | -0.87 |
| SACK reorder / DSACK | 1.3 / 0.4 | 63 811 / 425 | 123 047 / 1 543 | 5.2 / 3.9 | 0.9 / 0.07 | -0.80 |
| recoveries / undone | 4.0 / 0.3 | 87.3 / 50.8 | 178.8 / 161.9 | 15.7 / 1.9 | 6.1 / 0.2 | -0.90 / -0.80 |
| retransmits | 12.9 | 1 235 | 2 517 | 56 | 12.4 | -0.80 |
| deep cwnd collapses | 0.14 | 4.0 | 1.5 | 0 | 0.14 | -0.67 |
| inner RTO | 0 | 0 | 0 | 0 | 0.07 | 0.35 |
| RTT over minrtt (ms) | 135.5 | 12.4 | 26.0 | 32.7 | 142.2 | +0.90 |
| ping p50 (ms) | 194.9 | 47.3 | 59.9 | 57.0 | 130.5 | +0.90 |
| client ring drops | 0 | 0 | 0 | 0 | 0 | |
| p1 byte share | 0.301 | 0.213 | 0.262 | 0.266 | 0.305 | +0.90 |
| wire bytes per payload byte | 1.572 | 1.696 | 1.655 | 1.615 | 1.615 | -1.00 |

Witnesses held: H and LH print `[ORDER] hold_s=inf`, L and LH `lambda=inf`; gave_up is 0 exactly at lambda = inf; reorder is 0 at LH and V and
3 at H (a given-up packet that arrives late is still delivered, addendum section 11; reported, not gated).

What the gauges say (no mechanism is inferred, section 7):
- The reorder and PAWS gauges move against goodput across the arms (Spearman -0.87). L (lambda = inf, H = 0) has the most reorder and PAWS of any
  arm yet keeps 86 % of V's goodput, so reorder alone does not set the goodput; M (lambda = 124 and H = 0 both acting) is the worst arm. Whatever the
  mechanism, it needs both dials acting, consistent with the negative interaction.
- Queue moves the other way: the arms that keep their goodput (V, LH) queue the most (RTT 135-142 ms over minrtt; ping p50 131-195 ms), M queues
  least (12 ms; 47 ms). M's delay is lower because it sends less, not a seat of the cost.
- The path scheduler's share of bytes on p1 is 0.213 at M against 0.301-0.305 at V and LH (range 0.091, registered as within 0.02): the gauge moves
  with the goodput (Spearman +0.90). The soak and proof S rows had shown it unchanged 0.2 -> 0.3 on other cells. It is reported, not located: it could
  be a cause or a consequence of the lost goodput, and this session cannot tell which.

## Predictions (section 8): met and MISSED

| prediction | observed | |
|---|---|---|
| V on U2 17.0-18.0 | 17.44 | met |
| M on U2 11.5-15.5 | 11.83 | met |
| M - V in [-0.40, -0.05] | -0.388 | met |
| L - M in [-0.03, +0.05] (bounded) | +0.231 | **MISSED** (lambda is a seat here; the prediction came from rows without an outage) |
| H - M in [0, +0.25] | +0.284 | **MISSED** (a seat, larger than the interval) |
| LH - V within +-0.0513 | -0.0163 | met (point; the reading itself is UNRESOLVED by band) |
| M: receiver PAWS 150-550 | 748 | **MISSED** |
| M: recoveries 60-800 | 87 | met |
| M: content reorder 3 000-23 000 | 9 026 | met |
| M: gave_up 700-7 300 | 725 | met |
| H arm: PAWS 0 and reorder 0 | 0.5 / 3.1 | **MISSED** (reorder 3.1, PAWS 0.5) |
| L arm: gave_up 0 | 0 | met |
| queue: M RTT over minrtt at or below V's | 12.4 v 135.5 ms | met |
| queue: M ping p50 at or below V's | 47.3 v 194.9 ms | met |
| queue: M ring drops about 0 | 0 | met |
| scheduler: p1 share within 0.02 across arms | range 0.091 | **MISSED** |
| U1: M - V in [-0.10, 0] | -0.203 | **MISSED** |

Missed predictions are reported as missed; the design was not changed after the freeze.

## Reading

1. **The cost reproduces on the forwarded rig** (M - V -0.388, 17.4 to 11.8 Mbit/s; the soak had 17.8 to 12.6 with a local sender). The local sender,
   the faults, the short flows and the 2 h length are therefore not needed to see it; the soak-rig candidates of section 7 are not the seat.
2. **Both dials hold the cost, overlapping.** Removing lambda (+0.231), H (+0.284) or both (+0.372) recovers 59, 73 and 96 % of it; LH sits at V
   within -0.016 (unresolved against the band). So almost all of the loss is the two dials' own behaviour, little is the rest of 0.2 -> 0.3 (each
   arm's band is not separated from zero for that residual).
3. **A paced flow at half capacity (9 Mbit/s) also loses** (-0.203), so it is not a capacity-edge effect.
4. The prediction that lambda is bounded at S without an outage is refuted on this row; its source rows were unpaced or rated and carried no such load.
5. Not run (section 9): timestamps off, fault rows, 100+50 links, a rate. The scheduler-share drop is the one gauge this map leaves without an owner
   (a cause or a consequence of M's loss); it is the natural first gauge of a follow-up registration.

Owner-facing: no change is proposed here. The Realtime preset's held-TCP cost is the joint effect of lambda = 124 and H = 0 on a paced 18 or 9 Mbit/s
inner TCP; it is a known-limits item unless the owner wants a seat attacked (each seat would be its own registered change, one per VM session).
