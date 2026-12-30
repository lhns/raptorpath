# cap-j2-vm2: VM proof of the window cap J2 (VM2, 2026-12-20/21)

One change: main against main + J2. Registration `docs/results/reg-cap-j2.md` (written before any row; addendum A after
the unscored smoke, which amended one executes clause). Bulk was not run: auto and realtime took 13.7 h of VM time.

- **M** = github main `dcd96e99`, binary sha256 `3698d1393a77a347147176c7c4e53cddd0af1193e7f4d161d82e9bd5e7a95d06`.
- **J** = `cap-j2-vm` `b8082b85`, pushed to github and never to merge. It is `cap-law-2-screen` `5c2139de` with main
  merged in; the diff from main is only the seam's five files. Binary sha256
  `6af8de2b2fef184e5772f75334ceb0e512a05d72939e9147b8f1598426a8481a`. It runs with `RWM_WD_JCAP2=1` in both
  engines' env.
- Both binaries were built on VM2 in fresh target dirs. `transport::bbr_rs` passes 29/29 on the J tree.

Rig: main's `tools/soak/intake_rows.sh` with a forwarded sender. Rows run 120 s, with `RWM_DIAG=1` and the 500 ring. The rig copy
has four changes (`cap-j2-vm2/scripts/rig/`):
- the `H<n>` rows line;
- `--p0/p1-jitter`;
- row P24: a 40 kB/s download trickle for 24 s, then a bulk download;
- rows OW2/OW4: a server→client outage on path 0.

Links:
- S = 20+10 (20/40 ms, 0.5/1 % loss);
- H = 100+50 (same delays and loss);
- J = S with netem jitter ±8 ms on both paths.

Sessions (VM2 only; each ran under an on-VM `timeout`, with a waiter and no other load; no abort):

| session | content | UTC |
|---|---|---|
| so | outage stage | 19:53-20:30 |
| s1 | passes 1-2 | 20:31-01:14 |
| s2 | passes 3-4 | 01:17-05:55 |
| s3 | passes 5-6 | 05:56-10:39 |

Each pass ran auto and realtime, with M and J back to back per row, the order flipped per pass. That gives 264 scored cells.

Arm check:
- All 132 J cells have `xenv=RWM_WD_JCAP2=1` and J's sha; all 132 M cells have `xenv=none` and M's sha.
- J witness: `qw ≤ qcap` held on every read (at least 2 064 reads per cell, 0 violations), and qj2 advanced (≥ 346).

Data is in `evidence\release\cap-j2-vm2\`:
- per cell `s1|s2|s3/<pass>-<hint>-<link><row>-<arm>/`;
- the outage stage in `so/`;
- `cells.tsv` and `agg.txt` (all tables and per-pass numbers), from `scripts/cell.py` and `agg.py`;
- `outage.tsv`, from `scripts/outage.py`;
- `BINSHA.txt`.

The data is scrubbed: host name, user and home path removed, 0 residual hits. VM2 is idle and `~/cj2` is deleted.

## Verdicts

| preset (δ) | verdict | rows |
|---|---|---|
| **auto (0.5)** | **WINS** | DOMINATES: S-H22, S-H23, S-H24, S-D4, S-R1, H-D4P, J-D4, J-P24. WINS: S-P24 (g 0.973 is below its band, d 0.74). SAME: S-U2, H-D4 |
| **realtime (50)** | **DOMINATES** | DOMINATES: S-H22, S-H23, S-H24, S-D4, S-R1, S-P24, J-D4, J-P24. SAME: S-U2, H-D4, H-D4P |

No rail is broken on any row (g ≥ 0.973, d ≤ 1.007), and no row LOSES.

Two points for the owner:

**1. The verdicts depend on a scorer change made after s1** (`reg-cap-j2.md` addendum B).
- With the P24 restart tick as addendum A wrote it, three P24 rows are VOID, and both verdicts are WITHHELD:
  - auto S-P24: cap 1.75 BDP;
  - auto J-P24: cap 0.97 BDP;
  - realtime J-P24: cap 1.63 BDP.
- The cause is 5 of 24 cells whose "last tick before tb" already shows the restart. That tick has θ 0.92-1.0 and
  cap 446-486 kB; the tick before it has θ 0 and cap 10-18 kB.
- With the corrected tick, all rows execute (cap at the restart 0.11-0.21 BDP).
- The coordinator rules on which reading stands.

**2. The first second at realtime costs much more than the sim's accepted 0.93 / 0.978.**

| realtime row | b1 J/M | b3 J/M |
|---|---|---|
| S-P24 | 0.50 | 0.60 |
| S-R1 | 0.55 | 0.74 |
| pooled over 11 rows | 0.82 | 0.89 |

- b3 is below M in 5 of 6 passes on S-P24 and on S-R1.
- By b10 the cost is gone (0.94-0.96 on those rows).
- The registration scores the first second as a prediction, not a rail, so realtime's class stays DOMINATES. The
  cost belongs next to it.

The goodput risk registered at 100+50 did not happen:
- H-D4: g 1.030 at auto, 1.024 at realtime;
- H-D4P: g 1.100 at auto, 0.987 at realtime.

### Auto (mean of 6; U = ln gp − 0.5 ln ping p50)

| row | gp M / J (g) | ping p50 M / J (d) | p95 M / J | dU, passes > 0 | W/BDP p0 M→J | netq p50 p0/p1 M→J |
|---|---|---|---|---|---|---|
| S-U2 | 17.56 / 17.33 (0.987) | 72 / 72 (1.007) | 120 / 332 | −0.017, 1/6 | 4.76→2.11 | 0/0 → 0/0 |
| S-H22 | 21.13 / 21.28 (1.008) | 106 / 93 (0.877) | 363 / 154 | +0.072, 6/6 | 4.50→2.14 | 17/15 → 15/10 |
| S-H23 | 21.94 / 21.67 (0.988) | 218 / 119 (0.546) | 469 / 358 | +0.288, 6/6 | 4.59→2.31 | 56/101 → 22/21 |
| S-H24 | 22.51 / 22.56 (1.002) | 248 / 126 (0.510) | 532 / 458 | +0.338, 6/6 | 3.71→1.84 | 43/120 → 7/28 |
| S-D4 | 20.98 / 20.85 (0.993) | 226 / 160 (0.706) | 468 / 287 | +0.167, 6/6 | 3.79→1.93 | 21/39 → 0/8 |
| S-R1 | 21.19 / 21.31 (1.006) | 225 / 161 (0.714) | 452 / 298 | +0.174, 6/6 | 3.77→2.29 | 21/42 → 5/12 |
| S-P24 | 21.26 / 20.69 (0.973) | 220 / 162 (0.739) | 445 / 372 | +0.125, 6/6 | 3.62→2.04 | 18/36 → 3/6 |
| H-D4 | 53.02 / 54.61 (1.030) | 86 / 87 (1.006) | 126 / 134 | +0.027, 5/6 | 3.18→1.89 | 0/0 |
| H-D4P | 52.07 / 57.29 (1.100) | 87 / 86 (0.985) | 318 / 121 | +0.100, 5/6 | 3.09→1.82 | 0/0 |
| J-D4 | 20.88 / 20.50 (0.981) | 216 / 161 (0.743) | 436 / 296 | +0.129, 6/6 | 3.31→2.28 | 12/26 → 1/3 |
| J-P24 | 21.00 / 20.84 (0.992) | 207 / 155 (0.747) | 431 / 282 | +0.138, 6/6 | 3.21→2.04 | 11/29 → 0/3 |

### Realtime (U = ln gp − 50 ln ping p50)

| row | gp M / J (g) | ping p50 M / J (d) | p95 M / J | dU, passes > 0 | W/BDP p0 M→J |
|---|---|---|---|---|---|
| S-U2 | 16.96 / 16.90 (0.996) | 79 / 78 (0.986) | 311 / 304 | +0.73, 5/6 | 4.76→1.83 |
| S-H22 | 17.53 / 18.50 (1.056) | 178 / 97 (0.545) | 373 / 152 | +29.6, 6/6 | 4.31→1.65 |
| S-H23 | 17.31 / 18.24 (1.054) | 166 / 95 (0.573) | 355 / 154 | +27.8, 6/6 | 4.36→1.62 |
| S-H24 | 17.35 / 18.45 (1.063) | 182 / 94 (0.517) | 381 / 142 | +32.7, 6/6 | 4.37→1.60 |
| S-D4 | 16.43 / 17.19 (1.046) | 108 / 94 (0.867) | 180 / 170 | +7.1, 6/6 | 4.77→1.72 |
| S-R1 | 16.21 / 17.55 (1.082) | 102 / 91 (0.892) | 189 / 133 | +5.8, 6/6 | 4.77→1.66 |
| S-P24 | 16.07 / 17.21 (1.070) | 100 / 91 (0.907) | 175 / 132 | +4.8, 5/6 | 4.78→1.58 |
| H-D4 | 23.01 / 23.57 (1.024) | 67 / 67 (0.993) | 95 / 95 | +0.37, 3/6 | 2.20→1.47 |
| H-D4P | 22.64 / 22.35 (0.987) | 68 / 68 (1.001) | 96 / 99 | −0.10, 4/6 | 2.25→1.35 |
| J-D4 | 15.48 / 16.20 (1.046) | 107 / 100 (0.938) | 183 / 145 | +3.2, 5/6 | 4.78→1.97 |
| J-P24 | 15.33 / 15.88 (1.036) | 104 / 97 (0.932) | 180 / 148 | +3.5, 5/6 | 4.79→1.87 |

At realtime, J also lowers the TUN ring drops on S rows: from 900-1100 to 230-370 per row.

### First second (receiver side; every row starts after a period with only ping traffic. Bytes come from 128 KiB reads, so b1 is quantised to about 1.05 Mbit/s steps on every row: lean on b3 and on the sign counts)

| | auto b1 J/M | auto b3 J/M | realtime b1 J/M | realtime b3 J/M |
|---|---|---|---|---|
| S-P24 | 0.949 | 1.019 | **0.500** | **0.598** |
| J-P24 | 1.000 | 1.023 | 0.875 | 0.969 |
| pooled over the 11 rows | 0.888 | 0.936 | 0.821 | 0.886 |

Per-pass ratios are very noisy (for example, realtime S-P24 b1 per pass: 0.83 0.20 2.00 0.50 0.20 1.00). They are
noisiest at realtime, where M's own b1 is low (5.9 Mbit/s on S-P24 against 10.3 at auto). By b10 the cost is
gone everywhere (0.91-1.29). The registration scores the first second as predictions, not as a rail, because
the owner accepted the cost. But realtime S-P24, and realtime S-R1 (b1 0.55, b3 0.74), cost more than the sim's
accepted 0.93.

## Registered predictions, scored

| prediction | result | verdict |
|---|---|---|
| S-U2: g 0.99-1.01, d 0.95-1.05, W/BDP 1.5-2.5, SAME | auto g **0.987**, d 1.007, W 2.11/1.61, SAME. Realtime 0.996 / 0.986, SAME | held, except auto g is 0.003 below its range (J passes 5-6: 17.0 and 16.8) |
| S-H22: g 0.98-1.02, d 0.70-1.00 | auto 1.008 / 0.877; realtime g **1.056** / 0.545 | held at auto; realtime is better than predicted |
| S-H23/H24: g 0.98-1.03, d 0.45-0.80, W/BDP 1.3-2.0 | auto 0.988-1.002 / 0.51-0.55, W p0 2.31 / 1.84. Realtime g **1.054-1.063** / 0.52-0.57, W 1.60-1.62 | d held. H23 auto W is above 2.0. Realtime g is higher than predicted |
| S-D4, S-R1: g 0.97-1.05, d 0.45-0.80, netq down ≥ 30 %, W/BDP 1.3-2.0 | auto 0.993-1.006 / 0.71, netq down 71-100 %, W p0 1.93 / **2.29**. Realtime g 1.046 / **1.082**, d **0.867 / 0.892** | held at auto, except S-R1's W is above 2.0. At realtime d misses: main's realtime ping is only 102-108 ms, so the gain is smaller |
| S-P24: g 0.97-1.03, d 0.45-0.85, b1 0.88-0.97, b3 0.95-1.00 | auto 0.973 / 0.739, b1 0.949, b3 1.019. Realtime g **1.070**, d **0.907**, b1 **0.500**, b3 **0.598** | held at auto (b3 a little higher than predicted). Missed at realtime |
| H-D4, H-D4P: g 0.90-1.00 (rail at risk), d 0.85-1.05, probes 0.85-1.05 | auto g **1.030 / 1.100**, realtime 1.024 / 0.987; d 0.985-1.006; probes 79/83 → 78/81 ms (auto), 64/66 → 64/66 (realtime) | the risk did not happen: goodput is equal or higher |
| J-D4: g 0.97-1.05, d 0.45-0.85, m̂ p0 below 40 ms by up to 16 | auto 0.981 / 0.743. Realtime 1.046 / **0.938**. m̂ p0 is 37.5-38.0 ms (auto) and 34.6 (realtime) | auto held. Realtime d missed. Jitter lowers m̂ by only 2-6 ms |
| J-P24: g 0.97-1.03, d 0.45-0.85, b1 0.85-0.96, b3 0.94-0.99 | auto 0.992 / 0.747, b1 **1.000**, b3 **1.023**. Realtime g **1.036**, d **0.932**, b1 0.875, b3 0.969 | auto better than predicted. Realtime d missed |
| pooled b1 over all rows 0.88-0.98 | auto 0.888, realtime **0.821** | auto on the edge; realtime missed |
| Executes: bind ≥ 0.5 on S/J, ≥ 0.3 on H; R̂ present ≥ 0.9, first R̂ within 15 s; floor share < 5 % | bind p0: S/J 0.53-0.78, H 0.95-1.00. R̂ present 1.00 on every row. R̂ already existed at load start, set by a ProbeRtt in the ping-only phase. Floor share ≤ 0.005 | held |
| P24 restart: b̂/L ≤ 0.02, θ > 0 in the first second | b̂/L 0.082-0.093 (auto, max 0.116) and 0.036-0.041 (realtime). Cap at the restart 0.11-0.26 path BDP. θ > 0 in 24 of 24 J P24 cells | b̂/L **missed**, as the smoke foresaw: the trickle's opening burst. The amended executes clause holds |
| R̂ check: R̂/m̂ 1.00-1.15; netq p50 ≤ 1.25 q_allow; q_allow 15-40 ms (p0), 30-80 (p1) | R̂/m̂ **1.28-2.06** (auto p0 1.43-2.06, realtime 1.28-1.89). netq ≤ q_allow on every row (for example auto S-D4: netq 0/8 against q_allow 39/77). q_allow auto p0 33-62, p1 37-95; realtime p0 14-42, p1 42-61 | R̂/m̂ refuted: R̂ over-reads the loop on this rig. The queue clause held |

Falsifiers:
- **F1** (delay benefit): not met. d is 0.51-0.75 on S-D4, R1, H23, H24 and J-D4 at auto.
- **F2** (no S/J row below 0.97): not met. The lowest is 0.973 (auto S-P24).
- **F3**: not met.
- **F4: met.** R̂/m̂ is above 1.25 on every S row. The cap's margin on this rig is mostly R̂'s over-read
  (about 0.4-1.0 loop), not the 0.25 probe margin. Yet J still settles at W ≈ 1.6-2.3 BDP and cuts the wire queue
  to 0-28 ms.
- **F5: met at realtime.** S-P24 b1 is 0.50 (< 0.85) and b3 0.60 (< 0.94). Auto and J-P24 at realtime are inside.
- **F6: met marginally at auto.** S-U2 g is 0.987 (< 0.99). It is inside the noise band (0.98-1.02) and comes from
  passes 5-6. Realtime holds. S-U2 auto ping p95 rose from 120 to 332 ms in the means (p50 is unchanged); this is
  not diagnosed. Per pass, J's p95 is 97-109 ms in passes 1-4, then 554 and 1021 ms in passes 5-6. Those are also
  J's two lowest-goodput passes (17.0 and 16.8 against M's 17.7 and 17.6). It looks like two episodes, not a level
  shift. Not diagnosed.

## One-way outage stage (coordinator addition; its own finding, not part of the scoring)

Setup: rows OW2 and OW4 on S, auto, unlimited upload. Path 0 server→client goes dark for 2 s or 4 s from 30 s. n = 3 per arm.

Readout: the first client→server data datagram (≥ 1000 B) on path 0 at the server after the restore
(`so/*/OW*/ow-rx.txt`, `outage.tsv`).

| row | arm | stall after restore, s (per pass) | mean | data stopped after outage start, s | deaths / rejoin events |
|---|---|---|---|---|---|
| OW2 | M | 0.35 1.39 0.58 | 0.77 | 0.08 0.11 0.09 | 0 / none |
| OW2 | J | 0.20 1.23 2.01 | 1.14 | 0.22 0.03 0.52 | 0 / none |
| OW4 | M | 1.98 1.94 1.09 | 1.67 | 0.16 0.14 0.33 | 0 / none |
| OW4 | J | 3.65 0.35 0.70 | 1.57 | 0.07 0.03 0.25 | 0 / none |

What this shows:
- Both arms stop sending data on path 0 within 0.03-0.5 s of the outage start, so both are window-blocked.
- Both then wait 0.2-3.7 s after the restore for the next PTO probe. This is the known stall, and main has it
  as much as J does.
- J against M: +0.37 s on OW2 and −0.10 s on OW4. The falsifier (J > M + 0.5 s) is not met at n = 3, and the
  spread is ±1.5 s.
- No death and no `[RJ]` line on either side, as predicted (4 s is under the 6 s timeout).
- Goodput over the row is 19.5-20.8 Mbit/s on both arms.
- The registered stall ranges (0.1-1.0 s for 2 s, 0.2-2.0 s for 4 s) **missed for OW2 J**: its mean is 1.14 s.
  The other three means are inside. Single passes reach 2.01 s (OW2 J) and 3.65 s (OW4 J).

So J2 does not expose a new stall on this rig. The stall after a one-way outage is main's
(`rec-defect-ack-after-outage`) and is just as large under J2.

## Caveats and open points

- **The cold form was never exercised.** R̂ existed at load start on every row: a ProbeRtt in the ping-only phase
  set it. So the sim's 10-30 s cold period on held sources (cold cap g_s·b̂·m̂) is untested on the VM, not passed.
- **The clamp binds almost always on some rows.** H rows and S-U2 show bind 0.95-1.00 with bindw 0.00: the cap is
  below the model window on nearly every ACK event, and quinn is app-limited on all of them. The ring and the held
  source limit those rows, and the cap's window just sits above them. On S/J rows bind is 0.53-0.78, with bindw
  0.08-0.24. By CLAUDE.md's bind-fraction rule, the H/U2 values are a finding to record, not evidence for the
  law's shape.
- **Regimes not run:** the c2 regime (5 ± 3 ms) and a jittered 100 Mbit/s link (the sim's ljit breach cell). The
  netem jitter on S was mostly absorbed under load (m̂ only 2-6 ms below the no-jitter value), so J rows test a
  mildly jittered loop.
- The on-VM `timeout` for s2 and s3 was 17 900 s, not the registered 17 400 (both still under the 5 h cap; each
  session took 4.7 h).
- Bulk was not run: auto and realtime took 13.7 h of VM time. The registration lets Bulk be skipped without
  changing the other verdicts. On H-D4 the m̂ cap C lost 8 % at Bulk (`cap-ring.md`); that risk for J2 is
  untested.
- The noise bands come from `cap-ring.md`'s void session. H auto goodput moves ±15 % between passes (M H-D4:
  48.3-65.7), so H g ratios beyond ±4 % are within the pass noise.
- The P24 executes clause was amended after the smoke and before s1 (addendum A). The b̂/L prediction is scored
  as written (missed).
- The P24 restart tick: see the verdict section and addendum B. `scripts/cell.py` is the fixed version.
- The smoke data (5 cells) was deleted, as registered.
