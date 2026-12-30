# Rate pin at Realtime 100+50: what holds the inner TCP near 20 Mbit/s with `--rate-limit` (roadmap `rate-defect-realtime-rate-pin`)

Host-only diagnosis of the ladder session (`ladder.md`, data `ladder/run/`, 64 rows), no build, no VM. Scripts:
`../ratepin/cells.py`, `rows.py`, `plateau.py` (SP-relative; `python -I <script> evidence\release\ladder\run ...`).

## Answer (one paragraph; the binding and the accounting are measured, the cascade as the cause rests on host evidence: retransmit accounting, alignment, the prior diagnosis. §8 tests it)

The limiter **does** bind. At every sawtooth peak the inner TCP reaches R (per-second peak / R = 0.997-0.999 in PR, TR, MR),
the pacer waits thousands of times in that second, the flow's sojourn p99 goes to 10-12 ms, above the Realtime CoDel target
T = q(δ)·I + κ(δ)·R_t = 0.05 · 100 ms + 0 = 5 ms, and CoDel signals. iperf's TCP is not ECN-capable (CE delivered 0,
`mark=0`), so the signal is a drop. On the three arms with **order hold H = 0** (P, T, M all log `[ORDER] hold_s=0`), each
such drop starts the PAWS cascade already diagnosed in `docs/results/ohold-tcp-diag.md` (ADR-0097 known limit): the
retransmission overtakes originals still on the 40 ms path, the receiver's PAWS check discards them, and CUBIC cuts in a
chain to about 7 Mbit/s, then needs about 16 s to climb back to R, where the next drop happens. The mean of that sawtooth
is 0.29-0.43 R in iperf payload (about 0.40 R in inner IP bytes), about 20 Mbit/s for R = 50-64. v0.2.0 (V, in-order release, no PAWS) meets the same limiter and the same
5 ms target with a clean one-drop, one-cut sawtooth: 0.74 R in payload (about 0.82 R in IP bytes). So the rate pin is the owner-declared **H_Realtime = 0**
(ADR-0097) meeting a limiter whose Realtime target turns every peak into a drop. It is a consequence of a declared value and of
the shipped law, not a new engine defect: no engine form closes it without the owner re-declaring H_Realtime. The one defect found is in the gauge (`backlogged`), and it is what made the ladder
read "limiter not binding".

## 1. The limiter binds: `backlogged=0` cannot show it (gauge defect)

`entrance.rs` (identical in P, T and M; v0.2.0 differs only by the hash refactor `bucket()`/`flow_salt()`, shaper and CoDel unchanged):
`backlogged = !emptied`, and `emptied` is set by any `dequeue()` that finds the stage empty during the 1 s window. The engine polls
`try_read_packet` continuously, so one empty poll per second sets it, even while the pacer binds for most of that second.
`win_backlog_us` is accumulated (`dequeue`) and reset (`tick`) but never printed. The `achieved_mbit` doc comment says "over the
backlogged time", but the code divides by the whole window `dt_us`, so it equals the delivered rate. The witnesses that do show
binding are already in the line: the `wait` delta and `tau_bind`.

pass10, the peak second of the first cycle (`[ENTR]` client):

| cell | R | d_mbit | achieved | wait delta | soj_bulk_p99 µs | sig | backlogged |
|---|---|---|---|---|---|---|---|
| PR | 49.88 | 50 | 49.7 | +4481 | 12118 | 21 -> 23 | 0 |
| TR | 63.89 | 64 | 64.1 | +3772 | 10067 | 5 -> 6 | 0 |

In the ramp seconds below R the wait delta is 0. Over all rows, the per-second peak / R is 0.997 (PR), 0.997 (TR), 0.999 (MR) and
0.966 (VR) (`cells.py`).

**Fix form (fix branch, gauge only, no constant):** print the window's backlog share `win_backlog_us / dt_us` and the wait
delta, and compute `achieved` over `win_backlog_us` as its comment says, or drop the comment. Red-first test: a shaped stage
fed bursts above A that runs empty once per window must report a backlog share > 0 (today `backlogged=0`). Diag text only. It
touches `tun/entrance.rs`, so check the binid scope; it changes no decision. Not built (out of brief).

## 2. The chain, every rate row (18 rows PR/TR/MR, 6 VR; `rows.py`)

| | VR | PR | TR | MR |
|---|---|---|---|---|
| goodput / R (per row) | 0.74 (all 6) | 0.32-0.43 | 0.29-0.34 | 0.32-0.41 |
| entrance drops / row | 16 | 15-32 | 13-24 | 13-25 |
| inner retransmits / row | 16 | 745-1190 | 1142-1566 | 892-1072 |
| receiver PAWSEstab (data discarded) | 0 | 586-881 | 890-1214 | 641-792 |
| retx - PAWS - DSACK - entrance drops | 0 | 4-28 | 0-97 | 0-63 |
| client/server ring drops (rpath0 TX dropped) | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| deep collapses / row (d < 0.3x its 5 s max) | 0 | 5-7 | 6-7 | 5-7 |
| of these within 2 s of a CoDel signal | - | all | all | all |
| floor after a collapse (median, Mbit/s) | - | 5.6-9.3 | 6.3-8.1 | 7.0-9.4 |
| time from collapse back to 0.9 R (median, s) | - | 14-19.5 | 14-18 | 14-19 |
| RTO (TCPTimeouts) | 0 | 0 | 0 | 0 |

The retransmit accounting closes: every inner retransmit at a rate is an entrance drop, a PAWS discard or a spurious (DSACKed)
resend. Nothing comes from the ring or the links. Every deep collapse sits on a CoDel signal, and most signals (5-11 of 6-13 per row) fall in a
second at ≥ 0.9 R. VR: 16 drops, 16 retransmits, 16 recoveries, 0 PAWS, 0 deep collapses. A one-drop trace (pass10 PR, `ss.txt`
1 Hz): cwnd 576 -> 496 (ssthresh 480) -> 122 (ssthresh 115) in 2 s, 74 retransmits for 2 entrance drops, no RTO. The
regrowth runs at about 12 segments/s (pass10 PR), about 0.5 MSS per RTT (MSS 446 B from the Realtime TUN MTU 498, RTT about
47 ms). A reading, not measured: undone spurious recoveries (TCPPartialUndo 21-25/row) restart CUBIC's epoch at the current
window until a quiet stretch lets the convex phase reach R.

## 3. Why the same arms run 52-67 Mbit/s without a rate (`plateau.py`)

Without a rate the cascade happens too (deep collapses 0-4/row, PAWS 216-2898/row), but nothing drops at the peak. The
entrance stage never builds a queue (sig = 0-9 per row, vs 13-32 at a rate), so the flow rides a ~100 Mbit/s plateau set
by the links and the client ring (whose drops are the no-rate trigger losses, 0-2842/row) and waits in the wire queue (the
46-61 ms delay). With a rate every arrival at R ends in a drop:

| cell | top (row max, or R) | mean | mean / top | share of seconds ≥ 0.9 top | share < 0.3 top |
|---|---|---|---|---|---|
| P / T / M | 102-103 | 59 / 76 / 64 | 0.58 / 0.74 / 0.63 | 0.30 / 0.25 / 0.19 | 0.36 / 0.12 / 0.27 |
| PR / TR / MR | R | 21 / 23 / 23 | 0.42 / 0.36 / 0.44 | 0.09 / 0.07 / 0.10 | 0.44 / 0.57 / 0.43 |
| VR | R | 24.7 | 0.86 | 0.23 | 0.00 |

(`[ENTR]` d_mbit counts inner IP bytes of all flows, content stream included. At the Realtime TUN MTU 498 iperf payload is
446/498 = 0.896 of the IP bytes (`ss`: `mss:446 pmtu:498`), not 1448/1500 as `reg-ladder.md` assumed. So R = 0.95 × the payload
mean is about 0.85 × the IP-byte mean, and goodput / R in §2 is payload over an IP-byte limit. Bring-up seconds skipped.)

R = 0.95 × the no-rate **mean** halves the peak, because the no-rate mean is about 0.6 of the no-rate peak, and at a rate the
arms then lose a further ×0.4 to the cascade. "About 20 Mbit/s whatever R" does not mean R has no effect. Peaks track R
exactly, and the R range here (49.9-63.9, ln 0.25) is about one goodput band (0.15), so the data cannot tell "∝ R" from
"constant".

## 4. Candidates from the brief, ruled in or out

- **Realtime CoDel target (q(δ)·I = 5 ms, κ = 0)**: ruled in as the trigger, not the size. It is the same law in every arm and is
  what V meets at 0.74 R. The engine caller (`net/diag.rs` `entrance_inputs`) is the same in v0.2.0 and main.
- **Token bucket / burst**: ruled out. τ = max(MTU/A, L̂) ≈ L̂ ≈ 4-6 ms. Peaks reach R, so it does not cap below R.
- **Per-path vs total**: ruled out. `RateLimit::Total` (one number), and peaks equal the configured total.
- **Units / hint**: ruled out. `seam_mbit` = R exactly, and the peak in inner IP Mbit/s = R.
- **Something that engages only with a rate**: yes, the pacer itself. It moves the bottleneck into the stage, where CoDel acts,
  as designed (ADR-0094).
- **Inner TCP under the shaped path**: this is the size of the loss: the PAWS cascade on H = 0 arms (§2).

## 5. Defect or law consequence

A consequence of the owner-declared value **H_Realtime = 0 s** (ADR-0097; owner 2026-12-26: "H 0 is not meant to carry tcp
usually"). The shipped entrance law T = q(δ)·I + κ(δ)·R_t at Realtime then guarantees one trigger loss per cycle.
`ohold-tcp-diag.md` already showed that no engine form closes the cascade without reading the inner protocol. Its rate arm
(B0r, 70.6 Mbit/s, local-sender rig) reached 23.6 Mbit/s, a third of its R. Whether it ever bound is not recorded in the kept
files (no `[ENTR]` lines in `evidence\release\ohold-tcp-diag\vm1\*B0r*`), so the amplification at a binding rate was not tested there. The only defect is the `backlogged`
gauge (§1, fix branch). No law term or constant is proposed.

**tdseat reconciled.** Auto and Bulk run H = ∞ (no reordering, no PAWS), and κ(δ) > 0 gives a larger target
(T = q·I + κ·R_t), so a drop at R costs one ordinary cut there, as on V. tdseat's "the rate bound only a few percent of seconds"
was read from `backlogged=1` seconds, so §1's gauge under-reads it too. The bind fraction there is unknown, not low.

## 6. What it means for the known-limits claim

The README promises "about 75 % (Realtime) of the limit" and "about 65-85 % of the unlimited speed" at 0.95× (not
"0.95× the speed"). v0.2.0 meets it (VR 0.74 of R, 0.70 of unlimited, in payload).
The README's "a few percent" payload-vs-IP gap is about 10 % at the Realtime MTU 498. On main (0.3 preview, H = 0) at 100+50 a single
inner TCP gets about 0.35 of the limit and about 0.33 of its unlimited speed. The `known-limits.md` PAWS item ("about 20 %")
describes the no-rate case. With a rate the same mechanism costs about two thirds. Both texts need the Realtime 100+50 with-rate
number (coordinator's edit; I did not touch docs).

## 7. Should 0.3's Realtime be judged with a rate

Yes: the rate cell is the primary Realtime cell for 0.3. Caveat: it does not separate H = 0 builds on delay either
(TR - PR +0.1 ms), because their load is pinned at about 0.4 R. What it resolves is main against v0.2.0 at equal goodput. It is the documented use. Its delay is resolved (ln d_mean sd
0.0015-0.0033 against 0.27-0.34 without a rate), and the engine's delay differences show there (MR - VR -0.441, band 0.004).
Its inner-TCP goodput, however, measures the PAWS cascade and not the engine: PR, TR and MR are identical within the band, so
that goodput cannot discriminate H = 0 builds. Score Realtime-at-rate on content delay. Report inner-TCP goodput at rate as
the known-limit number, not as a rail verdict between two H = 0 builds. Use the no-rate cell for engine speed. Using the
goodput rail this way is a scoring-rule point for the owner to confirm.

## 8. One-session VM check (registration draft, NOT launched)

**Question.** Is the with-rate goodput loss the PAWS cascade? **One change:** TCP timestamps off in both app namespaces. This
is an endpoint change, with the engine binary unchanged.

- Arm: main `4a70bd11` binary only (the ladder's M build procedure, fresh target dir, sha256 recorded).
- Cells: `MR` (as in the ladder: `--rate-limit 53.32`, the ladder's `rates.txt` M value, diag 1) and `MRn` (the same, plus
  `OTD_TS=0`). Realtime, links p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %, row D4 + `--content-udp 600` + ping, 120 s,
  forwarded sender. n = 6 per cell, alternating order per pass. Never shorten rows or cut n.
- Rig: main's `tools/soak/intake_rows.sh` at `4a70bd11` plus two hooks of `otd/intake_rows_diag.sh`, nothing else: the
  10 Hz `ss`/TcpExt sampler (the `fast-snd.txt`/`fast-rcv.txt` lines near line 299, same in both cells) and the timestamps hook, lines
  235-238 (`nca`/`nsa sysctl -qw net.ipv4.tcp_timestamps=$OTD_TS`, and `otd.txt` recording the value read back in both
  namespaces). `nca`/`nsa` exist in main's rig (lines 141-142).
- Witness per row: `otd.txt` shows ca = sa = 0 (MRn) or 1 (MR); `[ORDER] hold_s=0`; `seam_mbit=53.320`; a per-row bind
  witness: at least one second where `sig` steps and the `wait` delta is > 0. Peak d / R is reported, not thresholded.
  Content gate as in the ladder. A 10 Hz `ss` sampler is included (`otd` rig's `fast-snd.txt`/`fast-rcv.txt` hook), to show
  the chain step by step.
- Deep collapse as defined in `ohold-tcp-diag.md` (cwnd < 0.3 × its 5 s max); this report used the same 0.3 × 5 s rule on d_mbit.
- Bands: as `reg-ladder.md` (floor from `null-vm1-rt.md`). At n = 6 the goodput band is about 0.15 ln.
- **Prediction (registered):** MRn receiver PAWS = 0, deep collapses about 0/row, goodput / R in the range V reached
  (0.74), so Δln goodput MRn - MR about +0.6 to +0.8 (OUT). Delay stays near 22.9 ms (the limiter still holds the queue).
  **Falsifier:** Δln goodput MRn - MR inside band95 with PAWS = 0. Then the cascade is not the seat, and the next reading
  is the 5 ms target with spurious-recovery epoch resets, which stay present without timestamps (`ohold-tcp-diag` Bn: 45.8
  recoveries entered, 16.0 net). **In between** (OUT but MRn goodput / R well under V's 0.74): the cascade is part of
  the loss. The rest is reported with MRn's deep-collapse and recovery counts, not attributed.
- Time: 12 rows × about 210 s ≈ 45 min plus one build.

An `order_hold_s = inf` arm would also answer it, but it may run below R and never bind, so it was left out (one change per
session).

## Open

- The exact kernel path of the two-step cut (576 -> 496 -> 122) is read from 1 Hz `ss`. The VM check's 10 Hz sampler covers it.
- The gauge fix branch (§1) is not built.
