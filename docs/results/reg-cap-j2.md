# Registration: VM proof of the window cap, round-2 form J2 (VM2, 2026-12-20)

Written before any scored VM row. Owner decision 2026-12-20: accept J2's first-second cost on ping-then-download
starts (`cap-law-2.md` §4 option 1) and run its VM proof. Form, rule and sim results: `cap-law-2.md`,
`cap-law-2-rule.md`. This file does not change after the first scored row; any later note goes in an addendum
marked as such.

## 1. Arms (one change: main against main + J2)

- **M** = github main `dcd96e99`, built on VM2 in a fresh target dir. No `RWM_*` env apart from `RWM_DIAG=1`.
- **J** = branch `cap-j2-vm` `b8082b85` = `cap-law-2-screen` `5c2139de` with main `dcd96e99` merged (clean merge).
  `git diff dcd96e99 b8082b85` touches exactly the seam's five files: `transport/bbr_rs.rs`, `bbr_rs/rev.rs`,
  `transport/cc_sim.rs` (test-only), `transport/quic.rs` (one `[WD]` print), `tests/sim_s0_screen.rs` (test).
  Built on VM2 in its own fresh target dir. Run with `RWM_WD_JCAP2=1` in BOTH engines' env (rig `--xenv`), plus
  `RWM_DIAG=1`. With the env set, `window() = min(model window, C)`,
  `C = max(b̂·(R̂ + (g(θ) − 1)·m̂), θ·2·init_cwnd) + W_min` (cold: `R̂ + (g(θ) − 1)·m̂ := g_s·m̂`), frozen in
  `cap-law-2-rule.md`. Without the env the J binary computes the same window as main plus per-ACK gauge
  arithmetic and extra `[QCC]` tokens (`qw qcap qcapb qcapt qcapw qrh qth qjg qj2`); main's binary prints none of
  these, so the gauges exist only in J. No identity arm (J binary, env off) is run: it is not the change under test.
- Arm check per cell: `meta.txt` `xenv=RWM_WD_JCAP2=1` and `bin_sha256` = J's sha on every J cell, `xenv=none`
  and M's sha on every M cell. Engine-side witness on every J cell, client and server log: `qw ≤ qcap` on every
  `[QCC]` path read with `qcap` > 0 (window() is clamped; with the env off `qw` exceeds `qcap` in Startup), and
  `qj2[0] + qj2[4]` > 0 at the end on at least one path (floor-term and cold-bind counts advance only under
  `wd_jcap2`). A J cell failing either is void. (`qcap` > 0 alone is not a witness: the J binary computes it with
  the env off too.) The driver aborts on an unknown arm, link, hint or row; cell files are LF.

## 2. Rig and rows

Rig: github main's `tools/soak/intake_rows.sh` (`dcd96e99`, = `421f0a5d` for `tools/soak`; forwarded sender in
its own netns), 120 s per row, `--diag 1`, TUN ring default (500). Deviations, all in the rig copy only
(`evidence\release\cap-j2-vm2\scripts\rig\`):
1. `H[0-9]*) rate="${R#H}M" ;;` (held rows, as in `sxa-vm1/scripts`).
2. `--p0-jitter J --p1-jitter J`: `netem delay <d> <J>` (uniform ±J; with `rate` set netem keeps packets in order).
3. Row `P24` (ping-then-download, as the sim's pre24): the tunnel and the 5 Hz ping run as for every row, then a
   40 kB/s download trickle (`iperf3 -R --fq-rate 320K -t 24`, its own TCP connection), then the bulk download
   (`iperf3 -R -t 120`, a new connection). The ping covers both phases; `events.txt` stamps the two starts.

Links:
- **S** = soak topology 20+10: p0 20 Mbit/s 20 ms 0.5 %, p1 10 Mbit/s 40 ms 1 % (rig defaults).
- **H** = 100+50 lossy: p0 100 Mbit/s 20 ms 0.5 %, p1 50 Mbit/s 40 ms 1 %.
- **J** = S with netem jitter ±8 ms on both paths (p0 20 ± 8 ms, p1 40 ± 8 ms one way): the jittered soak legs
  of `cap-law-2.md` §4 and the loop of the sim's ljit cell (20 ± 8 ms; ljit's 100 Mbit/s is not reproduced: on
  H the 500 ring limits goodput, so a rail break there could not be pinned on jitter). Not run: the c2 regime
  (5 ± 3 ms) and a jittered 100 Mbit/s link. netem with `rate` sends a packet no earlier than the previous one,
  so under a standing backlog the jitter is absorbed; how much jitter reaches the loop is read in the smoke
  (p0 `qrt_us` against 40 ms) and reported (m̂ per path on every J row).

Rows per preset (11): S-U2, S-H22, S-H23, S-H24, S-D4, S-R1, S-P24, H-D4, H-D4P, J-D4, J-P24.

Presets: auto and realtime (off-Bulk; scored). Bulk if time allows after both are complete (sessions 4-5,
same rules, same rows; reported as its own preset verdict; its absence does not change the other verdicts).

n = 6 passes per preset. Within a pass every row runs M and J back to back (M first on odd passes, J first on
even), rows rotated by pass, preset order alternated by pass. Sessions (each ≤ 5 h, on-VM `timeout 17400` +
waiter, VM otherwise idle, copy only after a session ends):
- s1: passes 1-2, auto + realtime (88 cells); s2: passes 3-4; s3: passes 5-6. (Bulk: s4 passes 1-3, s5 4-6.)
An unscored smoke precedes s1 (J arm: S-P24 and J-D4 at 45 s, S-H23 at 120 s; M arm: J-P24 at 45 s) to check
the rig changes (trickle rate ≈ 0.32 Mbit/s, jitter in the netem config and in m̂, ring qlen 500), the J witness
and cell.py on J tokens; its findings go in an addendum before s1; it is deleted, not scored.

## 3. Scoring

Per row and preset, over the 6 passes (paired by pass):
- g = mean goodput J / mean goodput M; d = mean ping p50 J / mean ping p50 M (5 Hz ping over the bulk run).
- U = ln(goodput) − δ·ln(ping p50), δ = 0.5 (auto), 50 (realtime), 0.005 (bulk); dU per pass = U_J − U_M.
- **Rails**: g < 0.95 or d > 1.25 is a broken rail = **TRADE** (for the owner). This is the common brief's
  rail-TRADE, not `guard-offbulk.md`'s GUARD-U classes; the classes below are this registration's.
- Noise bands (an effect inside them is not read as a change): goodput g within 0.98-1.02 on S and J links,
  0.96-1.04 on H; delay d within 0.95-1.05. Source: `cap-ring.md`'s void s0, six same-binary runs per cell:
  goodput ±2-3 % (H auto ±7 %), ping S auto 252-328 ms, S realtime 113-128, H 60-92; a mean of 6 against a mean
  of 6 roughly halves that.
- Row class (rails intact):
  - **DOMINATES**: dU > 0 in ≥ 5/6 passes, at least one axis better beyond its band (g above, or d below), and
    neither axis worse beyond its band.
  - **WINS**: dU > 0 in ≥ 5/6 passes and at least one axis better beyond its band, the other worse beyond its band.
  - **LOSES**: dU < 0 in ≥ 5/6 passes and at least one axis worse beyond its band.
  - **SAME**: everything else (sign test not met, or both axes inside their bands).
- **Preset verdict**: TRADE if any row is a TRADE; else LOSES if any row LOSES; else DOMINATES if every
  non-SAME row DOMINATES and at least one does; WINS if at least one row WINS or DOMINATES; SAME if all rows
  are SAME.
- **First second (P24 and every row)**: b1, b3 (first 1 s / 3 s of the bulk download, receiver side) are scored
  as predictions with falsifiers (F5), not as a rail: the owner accepted the first-second cost, and the rig's
  per-row b3 means move 0.93-1.08 between same-arm runs (`iw10-vm1.md`). The whole-row goodput rail applies to
  P24 as to every row.
- **Executes** (MD rule 1; a failing row is VOID, not a pass, and a void row withholds the preset verdict):
  on every saturated row (S-H23, S-H24, S-D4, S-R1, S-P24, H-D4, H-D4P, J-D4, J-P24), J arm, mean over passes:
  cap bind share (d qcapb / d qcapt over the loaded window) ≥ 0.2 on p0 (p1 reported). On P24 rows additionally:
  b̂/L ≤ 0.05 at the bulk start (last `[QCC]` before the first sender `[DIAG]` tick with src > 300 sym/s) and θ > 0
  within 1.2 s after it (the allowance is exercised). R̂ present share (1 − d cold / d events) and the engine time
  of the first R̂ after load start are predictions (F3), not a void gate: the sim's held sources took 10-30 s to
  their first R̂. Held rows U2, H22: reported only.

Reported, not scored: ping p95, b1/b3/b10 on every row (every row starts after a ping-only period, so each is a
ping-then-download start; pooled over rows per preset), W/BDP, b̂/L, Startup share, netem wire queue (netq p50 per
path), D4P probe p50 (udp/tcp), ring drops, intake sojourn, floor-term share (d qj2[0] / d events).

**R̂ check (soak rig, S rows)**: R̂/m̂ per path (medians of `qrh` and `qrt_us` over the loaded window), and the
queue the cap allows, q_allow = C/L − 2d (ms, median), against the measured wire queue netq p50.

Definitions (cell.py): loaded window = client `[DIAG]` ticks with good ≥ 0.3 × max, first + 10 s to last − 4 s.
Goodput = iperf3 sum_received of the bulk run. b1/b3 = receiver-side bytes of the first 1/3 one-second intervals
(reverse rows: client JSON intervals, exact; forward rows: iperf3 server log, 128 KiB-quantised).

## 4. Predictions (from the sim, with VM priors) and falsifiers

Priors used: main's auto numbers on this rig (`iw10-vm1.md` arm M, same CC as `dcd96e99`): S-D4 21.7 Mbit/s /
217 ms, R1 21.3 / 242, H23 22.5 / 240, H24 22.9 / 248, H22 21.8 / 131, U2 17.9 / 65; first second b1 11-14
Mbit/s. The m̂-cap seam C = 1.25·b̂·m̂ + W_min (`cap-ring.md`, 75 s rows, older main): S auto/realtime ping 0.43
/ 0.67 × at goodput 1.00 / 1.05; H auto/realtime goodput 0.91 / 0.94 (ring-limited: the capped inner flow still
bursts into the 500 ring). J2 equals C plus b̂·(R̂ − m̂) once R̂ exists, so it is at least as loose as C.
Sim (`cap-law-2.md`): held rows goodput identical, W/BDP 3.83 → 1.55-2.18; engine-sim wire queue cut 0.62-0.67
at goodput 0.99-1.00; pre24 b1 0.970 (c2), 0.969 (soak), 0.930 (ljit), b3 0.978-0.993; R̂ ≤ 1.0 × the
zero-queue loop.

| row | g (J/M) | d (J/M) | other | class predicted (auto / realtime) |
|---|---|---|---|---|
| S-U2 (held 0.6 link) | 0.99-1.01 | 0.95-1.05 | W/BDP 4.8 → 1.5-2.5 | SAME / SAME |
| S-H22 | 0.98-1.02 | 0.70-1.00 | netq p50 down | WINS or SAME / WINS |
| S-H23, S-H24 | 0.98-1.03 | 0.45-0.80 | W/BDP → 1.3-2.0 | DOMINATES or WINS / same |
| S-D4, S-R1 | 0.97-1.05 | 0.45-0.80 | W/BDP → 1.3-2.0, netq down ≥ 30 % | DOMINATES or WINS / same |
| S-P24 (bulk phase) | 0.97-1.03 | 0.45-0.85 | b1 0.88-0.97, b3 0.95-1.00 | WINS / WINS |
| H-D4, H-D4P | **0.90-1.00** (rail at risk) | 0.85-1.05 | D4P probes 0.85-1.05 | SAME or TRADE / TRADE risk |
| J-D4 (S + jitter) | 0.97-1.05 | 0.45-0.85 | m̂ p0 below 40 ms by up to 16 ms | DOMINATES or WINS / same |
| J-P24 (S + jitter) | 0.97-1.03 | 0.45-0.85 | **b1 0.85-0.96**, b3 0.94-0.99 | WINS / WINS |

Execution: bind ≥ 0.5 on saturated S and J rows (C read 0.63-0.83 there), ≥ 0.3 on H rows; R̂ present ≥ 0.9
on saturated rows, first R̂ within 15 s of load start; floor share < 5 %; P24 b̂/L at the restart ≤ 0.02 (b̂ ≈ 40 kB/s), θ > 0 in the first second.
R̂ check: R̂/m̂ 1.00-1.15 on S rows; q_allow ≈ 0.25·m̂ + (R̂ − m̂) + (b̂/L − 1)·(R̂ + 0.25·m̂), i.e. 15-40 ms on
p0 and 30-80 ms on p1 given main's b̂/L of 1.1-1.5; netq p50 ≤ q_allow + 25 %.
Pooled b1 over all rows (every row is a ping-then-download start): 0.88-0.98 × M.

Preset verdicts predicted: auto DOMINATES or WINS on S and J rows, with the H goodput rail the open risk (TRADE
if broken); realtime the same (U at δ 50 is dominated by ping).

Falsifiers (each refutes the named prediction, not the verdict rules):
- F1 (delay benefit on the soak rig): S-D4, S-R1, S-H23, S-H24 or J-D4 with d > 0.90 at auto.
- F2 (goodput neutral where the ring is not the limit): any S or J row with g < 0.97.
- F3 (cap executes as designed): bind < 0.2 on a saturated row (= void, section 3), or R̂ present < 0.8 on a
  saturated row.
- F4 (R̂ is the loop): R̂/m̂ median > 1.25 on any S row (the cap's margin is then R̂'s over-read, not the probe
  margin), or netq p50 > 1.25 × q_allow on a saturated S row (the queue is not where the form puts it).
- F5 (first second as the sim): S-P24 b1 < 0.85 or J-P24 b1 < 0.80, or any P24 b3 < 0.94.
- F6 (held rows harmless): S-U2 g < 0.99 or d > 1.05.

## 5. Extra stage: one-way outage (coordinator addition, registered before any VM row; its own finding)

Reason: after a short one-way outage a window-blocked sender sends nothing until its next PTO probe (sim:
0.87 s / 1.73 s with a smaller window; `iw10-outage.md`, `ack-after-outage.md`). J2 holds the window near
1.5-2 BDP, so it may expose the same stall. This stage does not enter the cap's scoring rows or preset verdicts.

- Rows `OW2`, `OW4` (rig copy, deviation 4): link S, auto, unlimited upload (the client is the data sender, as in
  the sim's O1s-s2c), path 0 server→client dark for 2 s / 4 s from 30 s after the load starts (iptables DROP on
  the client's INPUT from `rpc0`; client→server keeps flowing). `tcpdump` in the server namespace records the
  client→server UDP arrivals on path 0 from 28 s to the restore + 12 s (`ow-rx.txt`: time, length; pcap deleted).
- Arms M and J as above; n = 3 per row (12 cells), M/J back to back, order alternated; its own short session
  `so` (≈ 35 min), same VM rules.
- Read: stall = first data-size (≥ 1000 B) client→server arrival on path 0 at or after the restore, minus the
  restore time; the arrival gap spanning the restore and how long before the restore data stopped (a window-full
  sender stops ≈ one window after the outage starts); deaths/generation from each side's last `[RJ]` line
  (none = no rejoin event, 0 deaths, gen 0) and death log lines; goodput.
- Prediction: M's window is ≈ 4-5 BDP (≈ 450 kB on p0), which a 20 Mbit/s sender fills in ≈ 0.2 s past one
  loop, so both arms are window-blocked within the outage; the stall is then set by quinn's PTO ladder in both
  (PTO ≈ srtt + 4·rttvar + max_ack_delay, doubling per probe without an ACK): stall 0.1-1.0 s (2 s) and
  0.2-2.0 s (4 s), J ≥ M (J's smaller window fills sooner, so its PTO count at the restore is higher or equal).
  No deaths (4 s < the 6 s dead-path timeout). Falsifier: J's stall > M's + 0.5 s mean on either row (the cap
  exposes the stall beyond main), or a death on either arm.

## Addendum A (after the unscored smoke, before s1; predictions and rails unchanged)

Smoke (2026-12-20 19:37-19:49 UTC, VM2, deleted after reading): J S-P24 45 s, J J-D4 45 s, M J-P24 45 s,
J S-OW2 45 s, J S-H23 120 s. Seats: M sha256 `3698d139...7e95d06`, J `6af8de2b...26a8481a` (built on VM2,
fresh target dirs). Rig checks: TUN qlen 500; netem `delay 20ms 8ms ... rate 20Mbit` / `40ms 8ms ... 10Mbit` on
J; jitter reaches the loop (J-D4 m̂ p0 35.2 ms, p1 75.5 ms against 40.9 / 80.6 on S); trickle 0.306 Mbit/s
(both arms); J witness holds on every J cell (`qw ≤ qcap` on 918-2146 reads, 0 violations; qj2 sums 664-1150);
cell.py and outage.py parse J tokens. Readings (one 45 s or 120 s cell each, not scored): S-H23 J ping p50 100 ms,
netq 8/15 ms, W/BDP 1.65/1.73, bind 0.73/0.49; R̂/m̂ 1.24-2.15 on S and J rows (R̂ over-reads on this rig; F4
stands as registered); S-OW2 J: data on path 0 stopped 0.02 s into the outage and resumed 1.64 s after the restore.

**One clause amended (executes, P24):** the smoke's b̂/L at the restart is 0.094 (J) and 0.12 (M), not ≤ 0.05:
the trickle connection's opening burst sets b̂ ≈ 235 kB/s on p0, and the max filter holds it through the
trickle (few rounds). The allowance is still exercised: the cap at the restart is 24 kB on p0 (0.24 path BDP,
against main's 480 kB Startup floor), θ = 0 on the tick before the restart and 1.0 on the first tick after. The
P24 executes clause becomes: cap at the restart (last `[QCC]` qcap before tb, p0) ≤ 0.5 × path BDP (b̂ has not
measured the link) and θ > 0 within 1.2 s after tb; b̂/L at the restart is reported. The rows, rails, classes and
predictions do not change (the registered b̂/L ≤ 0.02 prediction is scored as written).

## Addendum B (written after s1, during s2, before final scoring; a scorer change, for the coordinator to rule on)

The P24 executes clause of addendum A reads "the last `[QCC]` qcap before tb". Because `[QCC]` values are one tick
old and the `src > 300` tick lags, the tick at or just before tb sometimes already carries the restart. In 5 of 24
J P24 cells, that tick shows θ = 0.92-1.0 and qcap 446-486 kB (the floor θ·2·init_cwnd + W_min already engaged).
The tick before it shows θ = 0 and qcap 10-18 kB:
- s1 p1-auto-SP24;
- s1 p1-realtime-JP24;
- s2 p3-realtime-JP24;
- s3 p5-auto-JP24;
- s3 p6-auto-SP24.

The scorer was changed to read the last tick ≥ 0.6 s before tb (and θ over (tb − 0.6, tb + 1.2]).

| reading | auto S-P24 | auto J-P24 | realtime S-P24 | realtime J-P24 | consequence |
|---|---|---|---|---|---|
| as written (mean cap/BDP) | 1.75 | 0.97 | 0.12 | 1.63 | three rows VOID, both preset verdicts WITHHELD |
| changed tick | 0.17 | 0.21 | 0.12 | 0.11 | all rows executes ok; the verdicts stand |

The change was made after seeing s1's data. The coordinator decides which reading stands.
