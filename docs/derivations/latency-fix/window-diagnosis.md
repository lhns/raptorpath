# The bbr_rs window under a saturating download: bug route against the cap

Diagnosis and measurement. Nothing is merged and no engine behaviour changed on main.

Follows `release/delay-residual.md`. That diagnosis found:
- the queue at capacity sits on each path's wire (netem), at 100–250 ms;
- the `bbr_rs` window is 4.7–9.5 BDP;
- `[QCC]` reads Startup on 97–99 % of ticks on the held rows (H23/H24);
- b̂ reads 1.15–1.45 × the link.

This note checks the bug route first (roadmap nodes `cc-defect-bbrrs-app-limited` and `cc-defect-bbrrs-bhat-overread`), then measures the bug fixes and the cap side by side on VM1.

Code references are to main `16f7c7ff`. `bbr_rs.rs` and `hoff_gate.rs` are identical on `intake-diag2` `2cf039f5`. quinn-proto is 0.11.14 (Cargo.lock).

## 1. Code: what the window and the mode machine do (step 1)

### 1.1 Startup never exits on a held source, because every round is app-limited

The chain, with the lines that execute it:

1. **quinn sets its app-limited bit** at the end of every `poll_transmit`: `self.app_limited = buf.is_empty() && !congestion_blocked` (quinn-proto `connection/mod.rs:940`). `congestion_blocked` is set only when the window (`:608`) or the pacer (`:625`) stops a send. So the bit is true whenever quinn ran out of datagrams with both the window and the pacer open.
2. The bit reaches `bbr_rs` at every ACK event: `on_end_acks(now, in_flight, self.app_limited, …)` (`:1505-1510`) and `on_ack(…, self.app_limited, …)` (`:1592-1598`).
3. `update_round` re-opens the app-limited bubble on every event that carries the bit (`bbr_rs.rs:1053-1055`). So every packet sent while quinn keeps reporting app-limited is stamped app-limited too (`:325-329`). The per-packet stamp (the fix of `cc-defect-bbrrs-app-limited`) therefore follows quinn's bit and adds no independent evidence.
4. `update_model` ORs the two: `round_app_limited = app_limited || last_ack_app_limited()` (`:1123`), then calls `check_if_full_bw_reached(round_app_limited)` (`:1124`).
5. `check_if_full_bw_reached` returns at once on an app-limited round (`:1171-1173`). That return comes before the growth test and before the recovery clause (`:1184-1187`), so no app-limited round can ever end Startup.
6. In Startup the window grows by the acked bytes while `cwnd < T(2.885) + excess_acked`, and never decreases (`:929-939`). `excess_acked` is the event's current ack-aggregation excess (`update_ack_aggregation_bytes`, `:1477-1506`). So every ACK burst lifts the target by the burst, and the window keeps whatever it reached.

**Witness that it executes** (dg2, all 4 passes, sending peer, held and D4/R1 rows read over the loaded window, engine t = 45–155 s — the load starts at engine t ≈ 38 s, so the older t = 30–140 s window counted about 8 s of pre-load Startup; `[HOFF] app_limited` is the share of quinn's `on_end_acks` that carried the bit, `io_owner.rs:947-951` on the diag branch):

| row | Startup share p0 / p1 | quinn app_limited p0 / p1 | window / BDP p0 / p1 | b̂ / link p0 / p1 |
|---|---|---|---|---|
| U2 | 0.99–1.00 / 0.98–1.00 | 1.00 / 1.00 | 4.8 / 4.8 | 1.02–1.05 / 0.70–0.97 |
| H20–H21 | 0.99–1.00 / 0.97–1.00 | 1.00 / 1.00 | 4.8 / 4.8 | 1.08–1.18 / 0.94–1.11 |
| H22 | 0.99–1.00 / 0.98–0.99 | 1.00 / 1.00 | 5.3–6.9 / 4.8–5.8 | 1.26–1.33 / 1.24–1.50 |
| H23 | 0.98–0.99 / 0.97–0.98 | 1.00 / 1.00 | 5.8–7.4 / 6.8–8.4 | 1.28–1.38 / 1.45–1.55 |
| H24 | 0.45–1.00 / 0.97 | 0.56–1.00 / 1.00 | 4.0–8.4 / 6.9–9.7 | 1.12–1.34 / 1.31–1.52 |
| D4 | 0.02–0.16 / 0.04–0.26 | 0.02–0.17 / 0.02–0.20 | 4.0–4.8 / 3.3–4.3 | 1.22–1.30 / 1.12–1.21 |
| R1 | 0.02–0.32 / 0.04–0.45 | 0.01–0.35 / 0.01–0.39 | 4.1–4.8 / 3.4–4.2 | 1.16–1.36 / 1.11–1.17 |

- On every held row quinn's bit is 1.00 on every ACK event, and Startup holds 97–100 % of ticks.
- A second causal witness, from §4: under the cap (arm C) the window binds on H23 p0, quinn's bit falls to 0.14–0.15, and Startup exits (`qsx` = 1, Startup share 0.00). The same row on M keeps 1.00 and 0.98.
- H24 p0 in passes 2 and 3 is a natural experiment: there the bit fell to 0.80 and 0.56, and ProbeBw rose to 0.41 and 0.54.
- The rows of record (`ig`) agree: U1, U2 and S1 sit in Startup at 0.99–1.00 with the bit at 1.00, and D4 reaches ProbeBw on 0.90–0.95 of ticks.

**This is BBR's own rule, not a port error.** BBR skips the full-pipe test on app-limited samples (draft-cardwell-iccrg-bbr §4.3.2.2; Linux `bbr_check_full_bw_reached`). The sender really is app-limited at quinn on the held rows: the intake is empty (soj p95 0.1 ms) and quinn's queue runs dry.

What makes it pathological here is step 6:
- In real BBR, an above-link source fills the Startup window of 2.885 BDP. Rounds then stop being app-limited, and Startup exits.
- In `bbr_rs` the Startup window has ratcheted to 4.8–9.7 BDP on the ACK-aggregation excess, and b̂ has ratcheted too (§1.3). The window never binds before the inner TCP's own send buffer does.

There is one deviation from v1 in step 6:
- Linux v1 adds the aggregation cwnd only once `full_bw_reached` (`bbr_ack_aggregation_cwnd`). Chromium's `enable_ack_aggregation_during_startup` defaults off.
- quinn's port (and so `bbr_rs`, `:931-933`) adds `excess_acked` in Startup.
- That is the Startup-exit candidate fix S (§4).

**Against the closed-loop sim** (`intake-closed-loop` `000c968c`: unpaced bursty CUBIC, bbr_rs in ProbeBw 71–97 %, Startup 18–26 %, W ≈ 2.0–2.1 BDP):
- What differs is the source, not a VM-only effect. An unpaced CUBIC source's window exceeds the tunnel's, so quinn becomes window-blocked and stops reporting app-limited, and Startup exits. The VM's unlimited-CUBIC rows agree: D4 is in Startup on 2–26 % of loaded ticks.
- A paced source (iperf `--fq-rate`, the H ladder) offers at most the link rate, so quinn is never blocked and Startup never exits.
- The window gap (sim 2.0 BDP against D4's 3.3–4.8) is A plus b̂'s over-read. Both are fed by the ACK bursts on the return path (§1.3), which the sim's link FIFOs do not reproduce. Checked in §4.4: the sim's `qA` is 0.05–0.08 BDP against the VM's 0.9–2.3.

### 1.2 Does the hand-off gate make every round look app-limited?

**Not on the held rows.**
- The gate admits a first send while B_i < β_i = R_i·L_i/s_i, with R_i = 1.25·cwnd/srtt (`hoff_gate.rs:7-10`).
- On H20–H24, `hand_bind` (the share of turns the gate was closed) is 0.000–0.078.
- The pacer runs at 2.2–5.9 × the link and the window at 4.8–9.7 BDP.
- So nothing in quinn ever blocks, and quinn drains whatever it is handed. The intake is empty too.
- The rounds are app-limited because the whole sender is, not because the gate starves quinn while the intake holds data.

**Partly on D4/R1.** There the intake holds data (soj p50 53–328 ms), yet quinn's bit is set on 1–39 % of events, and `starve` (B = 0 with units waiting and the window open) is 0.06–0.34. That share is gate-made, but it does not hold Startup: D4/R1 reach ProbeBw on 55–98 % of loaded ticks.

### 1.3 Where b̂'s over-read comes from

The sample is `rate = Δdelivered / max(send_elapsed, ack_elapsed)` (`:379-388`), admitted raise-only when app-limited (`:403-406`).

Two separate mechanisms:

1. **The app-limited ratchet (held rows: 1.26–1.55 ×).**
   - With quinn's bit on every event, every sample is app-limited, and only a sample above the current b̂ is admitted (`:403`).
   - The windowed-max filter is never fed a lower sample, so it never expires its old maximum. b̂ is the running maximum of every over-reading sample since the start.
   - Witness: on H23 p0 at t = 60 s, `qal` = 39 920 sends stamped against 41 539 samples rejected as app-limited (`[QCC]`). b̂ rises with offered load up the ladder: 1.03 at U2, 1.13 at H20–H21, 1.3 at H22, 1.35–1.55 at H23/H24.
   - Same rule as BBR (Linux `bbr_update_bw` admits app-limited samples only if they raise the max).
2. **The per-flight bound is the pacer, and here the pacer is not BBR's (D4/R1: 1.08–1.33 ×).**
   - A per-flight sample is bounded only by the flight's own send rate (`bbrrs-overread-cause.md` §2, K10 DEFECT as a rate input).
   - In BBR that bound is pacing_gain·b̂ ≤ 1.25 b̂. But `bbr_rs` sets no pacing rate: "the ProbeBw gain cycle and the pacing rate are dropped (quinn's pacer reads neither)" (`:483-485`), and quinn's `Controller` trait has no pacing hook.
   - quinn paces at 1.25·W/srtt (`pacing.rs:92`). With W = 3–5 BDP that is 1.3–1.8 × the link on D4/R1 (§2).
   - So send_elapsed bounds nothing, and the over-read is set by how far the return-path delay falls across a sample.
   - On this rig the return path carries the inner TCP's ACK bursts, which the receiver's in-order hold releases (`delay-residual.md` §1.4). The ACK-side netem backlog swings from p50 35–53 to p90 70–190 packets. That is a far larger fall than the c2 jitter that gave +5–9 % in `bbrrs-overread-cause.md`.

### 1.4 The structural point: `bbr_rs` is BBR without its pacer

`bbr_rs` keeps BBR's windows:
- Startup: T(2.885) + e;
- ProbeBw: T(2) + A, with A the 10-round max ack height (`:921-925`).

It drops BBR's actual delay control, pacing at gain·b̂ with the 1.25/0.75/1 cycle. The window is BBR's backstop, and here it is the only brake.

With quinn pacing at 1.25·W/srtt, the window always binds when the source is unlimited (hand_bind 0.45–0.80 on D4/R1). The wire queue is then W − BDP:

```
  q_wire  ≈  W − b·m  =  (2·b̂/b − 1)·b·m + A          (ProbeBw, window-limited)
```

At an honest b̂ that is 1 BDP + A, and on this rig A is large. A, inferred as W − 2·b̂·m̂ on D4/R1, is 1.0–2.6 BDP: the receiver's ACK bursts set it.

So even both bug fixes leave about 2–3.5 BDP of wire queue on D4/R1:
- p0: 80–140 ms;
- p1: 160–280 ms.

The "≤ b̂·m̂ + A ≈ 12 ms" premise (`sender-queue-law.md` :245, :410) is the same expression. It was evaluated at c2's 11 ms RTprop and a small A (§3).

### 1.5 Pacing against the link, and which limit binds (step 2)

Sender `[HOFF]`, medians over t = 30–140 s, dg2 (4 passes):

| row | pacer R / link p0 / p1 | window-limited share (hand_bind) p0 / p1 | app-limited (quinn bit) |
|---|---|---|---|
| U2–H22 | 4.4–5.6 / 5.4–5.9 | 0.001–0.005 / 0.000–0.004 | 1.00 |
| H23–H24 | 1.4–2.6 / 2.7–3.2 | 0.02–0.18 / 0.03–0.08 | 0.56–1.00 |
| D4 | 1.44–1.53 / 1.41–1.55 | 0.57–0.64 / 0.59–0.68 | 0.02–0.20 |
| R1 | 1.34–1.83 / 1.29–1.72 | 0.45–0.75 / 0.48–0.80 | 0.01–0.39 |

- **Pacing is above the link everywhere.** That is structural: R = 1.25·W/srtt ≥ 1.25 × delivery whenever the window binds.
- **The pacer is never the binding limit on average.** When quinn holds data (gate closed), the window binds. That is 50–70 % of turns on D4/R1 and almost none on the held rows, where neither binds.
- **So the queue comes from the window's inputs:** the Startup ratchet, the over-read b̂ and A. But the step-2 premise "pacing above link ⇒ bug fix with no goodput trade" does not follow, because §1.4's 1 BDP + A remains at honest inputs. Section 4 measures how much the bug fixes move it.

## 2. Stored VM core rows: did the ~12 ms premise ever hold? (step 3)

`[DIAG]` per-path `wrtt − rtp` (quinn's wire RTT minus RTprop), sending peer, per-row median over t ≥ 5 s. The source is the scrubbed sessions fo2, oneway2, sm, rr and untangle: 576 c2/c8 rows plus 36 c1 rows, all stages and both seats. Script: `scratchpad/wd/scripts/rjq.py`.

| cell | path | rows | wrtt − RTprop p10/p50/p90 (ms) | in RTprop units p50 [range] | RTprop | Startup share |
|---|---|---|---|---|---|---|
| c2-100 | p0 | 192 | 3 / 6 / 10 | 0.46 [0.02–1.51] | 11.8 ms | 0.00 |
| c8-100 | p0 | 72 | 3 / 7 / 10 | 0.38 [0.04–0.86] | 16.1 ms | 0.00 |
| c8-100 | p1 | 72 | — / 41 / 46 | 0.88 [−0.89–1.18] | 48.8 ms | 0.00 |
| c1d/c1s-400 | p0/p1 | 36 | ≈ 0 | ≈ 0 | 3.3 ms | 0.00 |

- **On the perf rows the premise held.** Every registered baseline carries 6–7 ms at c2/c8 leg 0 and about 0.9 RTprop on c8's 49 ms leg, in Startup on no tick. That is about b̂·m̂ + small A in ms, as `sender-queue-law.md` assumed.
- **What breaks it on the soak rig** is four things together:
  - an RTT of 40/80 ms, so 1 BDP is 40/80 ms;
  - two heterogeneous legs that reorder, which gives receiver release bursts, then ACK bursts, then a large A and b̂ over-read;
  - held sources that keep `bbr_rs` in Startup;
  - D4's 2.3–3.0 RTprop of wire queue against c2's 0.46.
- **No registered baseline was measured on this regime.** The perf rows are short-RTT single-flow Bulk-type rows. The queue is specific to long, unequal legs and held or reordering loads, which is MF1's case.

## 3. Predictions registered before the VM rows (from the dg2 numbers)

Written before any row of §4 ran. Queues are per path, in BDP above propagation. "Window-limited" means W − BDP.

| arm | seam | held rows H23/H24 | D4/R1 |
|---|---|---|---|
| M | none (base `2cf039f5` behaviour) | reproduces dg2: ping p50 276–422 ms, Startup ≥ 0.95 | reproduces dg2: ping p50 390–790 ms |
| S | Startup window without `excess_acked` | window ≤ 2.885·b̂·m̂ ≈ 3.5–4.4 BDP, which binds under H23's demand, so Startup exits (`qsx` ≥ 1, Startup < 0.5). Wire queue then ≈ D4's, 2–3.5 BDP: ping changes by under 25 % | no change beyond noise (already ProbeBw) |
| K | b̂ sample = min(1-flight, 2-flight) | b̂ ratchet thinned (b̂/link down 0.1–0.2), but the window does not bind on held rows: ping changes by under 15 % | b̂/link 1.2 → about 1.1, W down about 0.2–0.3 BDP: wire queue down 10–25 ms on p0. Ping changes by under 15 % |
| C | W ≤ 1.25·b̂·m̂ + 4 MTU | W ≈ 1.6–1.9 BDP binds, so Startup exits. Wire queue ≤ 0.6–0.9 BDP (p0 ≤ 25–36 ms, p1 ≤ 50–72 ms). The overload moves to the intake (unlawed, 4 096 deep): intake soj rises, ping p50 not necessarily lower | same wire bound. Goodput −2 to −9 % (W1.2 A's range) |

If S and K leave the wire queue at ≥ 2 BDP and only C brings it under 1 BDP, the bug route alone cannot meet the release target.

## 4. VM measurement

### 4.1 What ran

**Binary.** Diag branch `window-diag` `c8ecd985`, pushed to github, never to be merged. It is `intake-diag2` `2cf039f5` (no merge of main; "M" below is that base's behaviour) plus:
- three test seams in `bbr_rs.rs`, read once from the environment, all off by default:
  - S, `RWM_WD_STARTUP_NOAGG=1`: Startup's target without `excess_acked` (v1);
  - K, `RWM_WD_K2MIN=1`: the k2min sample, a release port of the cfg(test) shadow in `bbrrs-overread-cause.md` §5.4;
  - C, `RWM_WD_CAP=1`: `window() = min(model window, 1.25·b̂·m̂ + min_cwnd)`;
- `[QCC]` tokens `qwd` (seam bits), `qw` (window), `qA` (max ack height), `qcap`/`qcapn` (cap value and bind counters) and `qsx` (Startup exits);
- `[WSTAMP]`: the receiver owner's one-way delay per path, `now_us − send_timestamp_us` at `read_datagram`. Both peers run on one host and `now_us` is wall clock plus a monotonic delta, so this is absolute;
- `intake_rows.sh --xenv`: passes the seam to both engines and records it in meta.txt.

**Build and checks.**
- Built on VM1, sha256 `c3887be0…78ac8e4`.
- `transport::bbr_rs` 27/27 pass with the seams off (Docker, fresh volumes, deleted after).
- A 40 s H23 smoke per arm showed the seam echo (`[WD] … bits 0/1/2/4`) and each gauge acting. Under C, `qw = qcap` and p0 left Startup (`qsx=1`) within 2 s of load.

**Session.**
- VM1, 00:21–03:24 UTC, under an on-VM `timeout` of 16 500 s.
- Rows: U2, H20–H24, D4, R1 at 120 s, hint auto, soak topology.
- 8 blocks in ABBA arm order (M S K C C K S M), each a full ladder with rotated row order, so 2 passes per arm and 64 rows.
- A top-up of M and C on H25–H27 (12 rows, 03:33–04:06), §4.6.
- VM left idle: no raptorpath, no rp- netns, no lock.

**Data and scripts.**
- Scrubbed copies: `scratchpad/wd/run/{M,S,K,C}{1,2}/`.
- Scripts: `scratchpad/wd/scripts/res.py` (per row), `ctl.py` and `budget2.py`.
- Controller gauges are read over the loaded window, engine t = 45–155 s.

### 4.2 Results (pass 1 / pass 2 where two numbers; otherwise the mean of both)

ms unless noted. "netq" is the netem queue above propagation, p50. "fwd A_x" and "hold R" are the receiver's `[LAT]` means per delivered symbol. W and A are in BDP (100 kB per path).

| row | arm | goodput Mb/s | ping p50 | ping p95 | intake soj p50 | netq p0 / p1 | fwd A_x | hold R | hole ms | Startup p0 / p1 | b̂/link p0 / p1 | W/BDP p0 / p1 | A/BDP p0 / p1 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| U2 | M | 17.9/17.9 | 64/65 | 96/97 | 0/0 | 0 / 0 | 2 | 13 | 20 | 1.00 / 0.99 | 1.03 / 0.81 | 4.8 / 4.8 | 0.3 / 0.1 |
| U2 | S | 17.9/17.9 | 65/64 | 91/96 | 0/0 | 0 / 0 | 2 | 13 | 20 | 0.99 / 0.99 | 1.04 / 0.79 | 4.8 / 4.8 | 0.3 / 0.1 |
| U2 | K | 17.9/17.9 | 65/63 | 95/90 | 0/0 | 0 / 0 | 2 | 13 | 20 | 0.99 / 0.99 | 0.98 / 0.60 | 4.8 / 4.8 | 0.3 / 0.1 |
| U2 | C | 17.8/17.9 | 65/64 | 93/98 | 0/0 | 0 / 0 | 2 | 13 | 19 | 1.00 / 0.99 | 1.03 / 0.81 | 1.4 / 1.1 | 0.2 / 0.1 |
| H20 | M | 19.8/19.8 | 77/77 | 129/122 | 0/0 | 7 / 0 | 6 | 15 | 16 | 0.99 / 0.99 | 1.15 / 1.02 | 4.8 / 4.8 | 0.4 / 0.1 |
| H20 | S | 19.9/19.9 | 79/77 | 118/119 | 0/0 | 8 / 0 | 6 | 14 | 15 | 0.99 / 0.99 | 1.11 / 1.12 | 4.8 / 4.8 | 0.4 / 0.1 |
| H20 | K | 19.9/19.9 | 79/76 | 118/119 | 0/0 | 8 / 0 | 6 | 14 | 15 | 0.99 / 0.99 | 0.99 / 0.83 | 4.8 / 4.8 | 0.4 / 0.1 |
| H20 | C | 19.8/19.8 | 78/78 | 120/110 | 0/0 | 9 / 0 | 9 | 12 | 13 | 0.00 / 0.99 | 1.04 / 0.99 | 1.4 / 1.3 | 0.3 / 0.1 |
| H21 | M | 20.9/20.8 | 80/81 | 127/128 | 0/0 | 12 / 0 | 9 | 12 | 12 | 0.99 / 0.99 | 1.17 / 1.06 | 4.8 / 4.8 | 0.4 / 0.1 |
| H21 | S | 20.9/20.9 | 81/80 | 131/126 | 0/0 | 12 / 0 | 9 | 14 | 13 | 0.99 / 0.99 | 1.14 / 1.02 | 4.8 / 4.8 | 0.4 / 0.1 |
| H21 | K | 20.9/20.9 | 81/81 | 127/128 | 0/0 | 12 / 0 | 9 | 15 | 14 | 0.99 / 0.99 | 1.01 / 0.91 | 4.8 / 4.8 | 0.5 / 0.2 |
| H21 | C | 20.7/20.7 | 81/80 | 121/124 | 0/0 | 9 / 0 | 10 | 11 | 13 | 0.00 / 0.99 | 1.03 / 1.06 | 1.3 / 1.4 | 0.3 / 0.1 |
| H22 | M | 21.8/21.8 | 129/90 | 223/155 | 0/0 | 24 / 18 | 25 | 21 | 26 | 0.99 / 0.99 | 1.27 / 1.29 | 5.2 / 4.9 | 0.6 / 0.2 |
| H22 | S | 21.9/21.7 | 108/117 | 222/236 | 0/0 | 27 / 18 | 27 | 23 | 29 | 0.99 / 0.99 | 1.33 / 1.45 | 4.8 / 4.8 | 0.5 / 0.2 |
| H22 | K | 21.8/21.9 | 123/111 | 233/204 | 0/0 | 31 / 26 | 28 | 22 | 27 | 0.99 / 0.98 | 1.05 / 1.00 | 5.1 / 4.9 | 0.7 / 0.3 |
| H22 | C | 21.7/21.6 | 83/82 | 128/127 | 0/0 | 6 / 3 | 11 | 13 | 14 | 0.00 / 0.99 | 1.00 / 1.10 | 1.3 / 1.4 | 0.3 / 0.2 |
| H23 | M | 22.4/22.3 | 310/356 | 635/772 | 0/0 | 100 / 206 | 106 | 105 | 124 | 0.99 / 0.98 | 1.41 / 1.55 | 7.7 / 7.4 | 1.7 / 1.4 |
| H23 | S | 22.6/22.6 | 250/244 | 486/425 | 0/0 | 71 / 148 | 84 | 72 | 91 | 0.98 / 0.98 | 1.35 / 1.55 | 4.8 / 4.8 | 1.5 / 0.6 |
| H23 | K | 22.4/22.0 | 316/315 | 643/686 | 0/0 | 90 / 183 | 106 | 92 | 108 | 0.99 / 0.98 | 1.04 / 1.11 | 5.7 / 7.5 | 1.5 / 2.1 |
| H23 | C | 22.7/22.7 | 87/84 | 135/130 | 0/0 | 0 / 8 | 14 | 13 | 14 | 0.00 / 0.99 | 0.99 / 1.11 | 1.3 / 1.5 | 0.3 / 0.2 |
| H24 | M | 22.5/22.4 | 367/410 | 893/921 | 0/0 | 111 / 222 | 149 | 129 | 140 | 0.89 / 0.97 | 1.35 / 1.44 | 7.6 / 7.9 | 1.8 / 1.4 |
| H24 | S | 23.4/23.6 | 250/212 | 554/514 | 0/0 | 56 / 126 | 96 | 71 | 77 | 0.33 / 0.62 | 1.11 / 1.26 | 3.4 / 4.2 | 0.9 / 0.6 |
| H24 | K | 22.8/21.9 | 331/410 | 849/927 | 0/0 | 110 / 177 | 135 | 116 | 115 | 0.79 / 0.78 | 1.02 / 1.01 | 6.7 / 5.9 | 1.6 / 2.1 |
| H24 | C | 23.6/23.5 | 94/92 | 144/151 | 0/0 | 0 / 13 | 16 | 16 | 18 | 0.00 / 0.48 | 0.99 / 1.09 | 1.3 / 1.4 | 0.3 / 0.2 |
| D4 | M | 24.2/23.7 | 572/666 | 1096/1083 | 164/197 | 46 / 78 | 143 | 154 | 93 | 0.13 / 0.18 | 1.21 / 1.17 | 4.6 / 3.5 | 2.1 / 1.1 |
| D4 | S | 24.1/24.1 | 581/635 | 1257/1160 | 197/164 | 36 / 68 | 125 | 144 | 89 | 0.04 / 0.04 | 1.19 / 1.11 | 3.9 / 3.3 | 1.5 / 1.0 |
| D4 | K | 22.9/24.3 | 416/655 | 1082/1155 | 57/262 | 36 / 64 | 124 | 134 | 89 | 0.15 / 0.19 | 0.99 / 0.99 | 3.9 / 3.3 | 1.7 / 1.2 |
| D4 | C | 24.8/24.9 | 743/885 | 1065/1229 | 590/655 | 0 / 0 | 25 | 44 | 33 | 0.00 / 0.00 | 1.02 / 1.02 | 1.3 / 1.3 | 0.4 / 0.3 |
| R1 | M | 24.2/23.6 | 758/481 | 1115/1102 | 295/90 | 39 / 76 | 136 | 160 | 104 | 0.04 / 0.04 | 1.21 / 1.17 | 4.0 / 3.6 | 1.6 / 1.4 |
| R1 | S | 23.3/24.2 | 324/707 | 586/1237 | 37/262 | 37 / 66 | 125 | 136 | 87 | 0.03 / 0.05 | 1.25 / 1.14 | 4.2 / 3.4 | 1.7 / 1.1 |
| R1 | K | 23.9/23.5 | 642/502 | 1140/949 | 229/106 | 41 / 68 | 133 | 135 | 86 | 0.16 / 0.22 | 1.00 / 0.99 | 4.1 / 3.4 | 2.1 / 1.1 |
| R1 | C | 24.7/25.0 | 726/823 | 1213/1171 | 590/655 | 0 / 0 | 25 | 43 | 33 | 0.00 / 0.00 | 1.02 / 1.02 | 1.3 / 1.3 | 0.4 / 0.3 |

### 4.3 Reading, arm by arm

**S (Startup window without the aggregation excess) — partial, held rows only.**
- H23 ping p50 goes from 310/356 to 250/244, and H24 from 367/410 to 250/212. Goodput is unchanged or up.
- But Startup still holds 0.98–0.99 on H23. The window only drops to 4.8 BDP, not to 2.885·b̂·m̂ ≈ 3.8, because of a second Startup floor: the `acked_bytes < init_cwnd` clause (`bbr_rs.rs:937`) with `init_cwnd` = 200 packets = 240 kB = 2.4 BDP here (`K_MAX_INITIAL_CONGESTION_WINDOW`, quinn's port of Chromium's *maximum* initial window). Startup's never-decrease rule then grows W to 2 × IW = 480 kB = 4.8 BDP before any loss or exit test. This is read from the code and from W pinned at 4.76–4.79 BDP on U2–H21 in every arm. No seam tested it (inference). That is why every held row, even U2, sits at exactly 4.8 BDP (§1.1). Linux grows on `delivered < TCP_INIT_CWND` (10 packets).
- The wire queue on H23 is still 70/150 ms (p0/p1).
- D4/R1 show no consistent change (one R1 pass better, the other worse).

**K (k2min b̂) — b̂ becomes honest, the window does not move.**
- b̂/link falls to 0.98–1.08 on every row, from 1.17–1.61. So k2min removes the over-read on this rig, including the app-limited ratchet.
- But W is unchanged (D4 4.1/3.7 against 4.2/5.0; H23 5.7–8.1 against 6.3–9.0), and so are the wire queue and ping. A rises to fill it. A is measured as excess over b̂, so a lower b̂ makes a larger A (H23 p1 A 2.1 against 1.1–1.6).
- This is §1.4's prediction: at honest inputs the window is still 2·b̂·m̂ + A ≈ 3.5–4 BDP.

**C (the cap 1.25·b̂·m̂ + 4 MTU) — removes the wire queue on every row, at no goodput cost.**
- W is 1.3–1.5 BDP on every row. The wire queue is 0–14 ms against 92–233 ms on H23/H24 and 35–90 ms on D4/R1.
- On held rows: Startup on p0 goes to 0.00 (`qsx` ≥ 1).
- Knock-on effects: holes shrink to 13–34 ms from 82–151, the in-order hold R to 11–45 ms from 102–183, and the TUN burst share to ≤ 0.24 from 0.49–0.65.
- **Held rows: delay fixed.**
  - H22–H24 ping p50 is 82–94 ms against 90–410, and p95 127–151 against 155–921. That is H21's level.
  - The intake stays empty (soj 0): the paced inner TCP's backlog stays in its own socket (unacked 207 against 808 on H23).
- **Unlimited rows: the queue moves into the intake.**
  - D4/R1 intake soj p50 is 590–655 ms (against 90–295), and ping p50 726–885 against 481–758, so it is worse.
  - This is the outcome predicted in §3 and in `delay-residual.md` §5: the cap must ship with the intake law.
- **Goodput:**
  - C is at or above M on every row: D4 24.8/24.9 against 24.2/23.7, R1 24.7/25.0 against 24.2/23.6, H24 23.6/23.5 against 22.5/22.4.
  - It is lower only by 0.1–0.2 Mbit/s on H20–H22 (≤ 1 %).
  - Well inside the 0.95 rail. W1.2 A's −1.9 to −8.5 % did not appear here.
- **The cap slows the ramp after idle.**
  - While idle, b̂ holds near the ping rate (`qbw` ≈ 35–46 kB/s in the smoke), so the cap starts at about 6 packets.
  - W then grows about ×1.25 per round, as b̂ follows the delivery the cap admits.
  - First-second goodput under C is 5–12 Mbit/s against 14–22 on M (U2, H23, D4, R1, both passes). It reaches steady state by the third second, at the cost of about 1–1.5 MB per start.
  - Steady-state rows hide this. Bursty, short and Realtime-after-idle sources were not tested and would pay it each time. A law version needs a start allowance (for example, not capping below the Startup target until the first full round).
- **Gauge caveat:**
  - `qcapn`'s third count ("in_flight + MTU ≥ cap") reads about 0. It samples in_flight after the event's acks are removed, so it is the wrong instrument for bind.
  - The bind evidence is `qw = qcap`. Two more readings show it: the cap sits below the model window on 69–99 % of ACK events, and quinn's queue is window-held (hand_bind) on 0.16–0.29 of turns on H23/H24 and 0.78/0.84 on D4.
  - The bind-fraction gauge needs fixing before any law version.

### 4.3b Section 3's predictions, scored

| arm | prediction | result |
|---|---|---|
| M | reproduces dg2 | **held**: H23/H24 ping 310–410, D4/R1 481–758 |
| S | Startup exits on H23 (share < 0.5) | **missed**: 0.98–0.99 (the 2×IW floor, §4.3). H24 partly: 0.26–0.40 |
| S | held-row ping change < 25 % | **missed in size**: H23 −19 to −31 %, H24 −32 to −48 % |
| S | no D4/R1 change | **held** (noise only) |
| K | b̂/link down 0.1–0.2 on held rows | **held, larger**: down 0.3–0.5, to 0.98–1.12 |
| K | W down 0.2–0.3 BDP on D4/R1 | **missed**: no consistent change (A rises) |
| K | ping change < 15 % | **held** on held rows; D4/R1 within pass-to-pass noise |
| C | W ≈ 1.6–1.9 BDP | **missed low**: 1.3–1.5, because b̂ reads honest (1.00–1.11) under the cap |
| C | wire queue ≤ 0.6–0.9 BDP | **held**: about 0 |
| C | Startup exits on held rows | **held on p0**, **missed on p1** (0.26–0.99; p1 stays app-limited) |
| C | intake soj rises on held rows | **missed**: stays 0. The paced source's backlog stays in its own socket |
| C | intake soj rises on D4/R1 | **held**: 590–655 ms |
| C | goodput −2 to −9 % | **missed**: 0 to +3 % steady state (but see the ramp cost) |

### 4.4 The closed-loop sim agrees (unpaced CUBIC, auto, seed 1; `intake-closed-loop` `000c968c` + the seams, Docker)

| arm | RTT p50 | intake p50 | wire queue p0 / p1 | hold/other | util | Startup p0 |
|---|---|---|---|---|---|---|
| M | 1345 | 1081 | 46.7 / 91.6 | 89 | 1.017 | 26 % |
| S | identical to M (seam echo bits 1; no Startup event had a non-zero excess) | | | | | |
| K | 1379 | 1113 | 46.4 / 91.3 | 92 | 1.015 | 18 % |
| C | 1316 | 1162 | 12.8 / 25.0 | 46 | 1.006 | 0 % |

- In the sim, too, the cap takes the wire queue to about 0.3 BDP at −1 % util, and the delay goes to the intake.
- Sim `qA` on M is 7.5 kB (p0) and 5.0 kB (p1), i.e. 0.05–0.08 BDP. The VM's 0.9–2.3 BDP A is a VM-path effect (the return-path ACK bursts) that the sim does not have.

### 4.5 Where the "unlocated" forward A_x on D4/R1 sits (receive-side stamp only)

Item (a) was built only in part. `[WSTAMP]` stamps at the receiver's owner. It splits the receiver engine from everything before it. It cannot split the sender's pacer and owner hold from the wire: there is no sender-side wire stamp.

Per path, means, from `[WSTAMP]` (owner one-way above its floor), qsamp's netem backlog, and `[HOFF]` B + dgq at the link rate (`scratchpad/wd/budget.tsv`).

**Receiver engine lag ≈ 0.**
- `[LAT]` A_x (engine arrival) equals the owner one-way above floor, weighted over the paths:
  - D4 M: 136/149 against 119–123 (p0) and 169–197 (p1);
  - C: 25 against 20/33.
- So the 50–80 ms is not the receiver engine delivering released bursts.

**The remainder is coupled to the wire queue.**
- On M, D4/R1 leave 30–38 ms (p0) and 53–70 ms (p1) beyond netem and quinn's queue.
- Under C, with the wire queue gone, the remainder is −7 to +8 ms.
- On M, 30–70 ms per path on D4/R1 **stays unlocated** between the sender's staging and the receiver's owner read. It could be the sender's pacer or owner hold, the receive kernel, or the netem conversion: that conversion (1 250 B per backlog packet) is itself off by up to −68 ms on H23 p1.
- It vanishes with the window-admitted queue under C. So it does not change the recommendation, but its seat is not shown.

**Reverse direction.**
- One-way above floor is 28–49 ms on M (D4/R1) and 10–19 ms under C.
- On the held rows: 23–62 ms (M), 3–4 ms (C).
- The reverse delay also follows the forward wire queue (ACK and ping traffic queued behind the burst releases).

### 4.6 Held overload above capacity (top-up: M and C on H25–H27, 2 passes, order M C C M, 03:33–04:06 UTC)

Under C the tunnel's steady-state capacity is about 24.7 Mbit/s (D4/R1). The H23/H24 rungs above stayed below it. This top-up crosses it.

| row | arm | goodput | ping p50 | ping p95 | intake soj p50 | netq p0 / p1 | hold R | Startup p0 |
|---|---|---|---|---|---|---|---|---|
| H25 | M | 21.8/23.1 | 465/446 | 1025/864 | 0/0 | 132,56 / 274,264 | 154/170 | 0.98/0.26 |
| H25 | C | 24.6/24.6 | 171/128 | 372/211 | 7/1 | 0 / 0 | 38/32 | 0.00 |
| H26 | M | 24.0/23.4 | 529/537 | 794/910 | 66/12 | 50,63 / 98,116 | 168/169 | 0.14/0.40 |
| H26 | C | 24.9/24.7 | 599/600 | 702/695 | 426/426 | 0 / 0 | 44/45 | 0.00 |
| H27 | M | 22.1/24.1 | 575/583 | 1070/837 | 0/82 | 86,49 / 374,105 | 195/180 | 0.59/0.15 |
| H27 | C | 24.6/24.9 | 636/611 | 731/725 | 459/459 | 0 / 0 | 45/44 | 0.00 |

- **At capacity (H25) the cap still wins:** ping p50 128–171 against 446–465, with goodput +1.5–2.8 Mbit/s.
- **Past capacity (H26/H27) a held overload lands in the intake, as D4 does.**
  - Soj is 426–459 ms and ping p50 599–636 against 529–583 on M, so p50 is worse.
  - p95 is better (695–731 against 794–1 070), and goodput higher (24.6–24.9 against 22.1–24.1).
- So "the cap alone fixes held sources" holds only up to the tunnel's capacity. Any source that outruns the tunnel needs the intake law.

## 5. Which route works

| route | wire queue | ping, held rows (H23/H24) | ping, unlimited (D4/R1) | goodput | verdict |
|---|---|---|---|---|---|
| S (Startup, v1 window) | −20–30 % | −20–45 % | no consistent change | same | partial: a second Startup floor (2×IW) holds W at 4.8 BDP |
| K (k2min b̂) | unchanged | unchanged | unchanged | same | fixes b̂ (to 0.98–1.08 × link), not the window (A compensates) |
| C (cap) | −90–100 % | 82–94 ms on H22–H24, 128–171 on H25; past capacity (H26/H27) 599–636, intake-bound (§4.6) | worse alone (intake 590–655 ms) | ≥ M − 1 % steady state; slower ramp after idle (§4.3) | removes the wire seat |

- **The bug route alone cannot meet the target.** With both inputs honest the window law is still 2·b̂·m̂ + A ≈ 3.5–4 BDP on this rig, because `bbr_rs` has no pacer (§1.4). Fixing the inputs only moves A.
- **The cap works.** It costs no steady-state goodput against the 0.95 rail (the worst row is −1 %, n = 2, one rig, bulk TCP only). On held sources up to the tunnel's capacity it brings the delay to H21's level by itself. Past capacity, the queue goes to the intake (§4.6).
- S+K combined was not run. That it would also leave W ≈ 2·b̂·m̂ + A rests on K's result and §1.4 (inference).
- **The intake law is still needed on top.** Under the cap, an unpaced CUBIC download (D4/R1, MF1's case) moves its whole queue into the intake: 590–655 ms soj, ping 726–885. The cap makes the intake the only seat, which is the one-δ-seat design (`sender-queue-law.md` §2.3) made true. The intake law then prices it.

## 6. Recommendation

1. **Ship the window cap as a law, paired with the intake law, not alone.**
   - Formula as `delay-residual.md` §5: W_i = min(W_i^bbr_rs, (5/4)·b̂_i·m̂_i + min_cwnd). It is δ-free, ρ-free and hint-free.
   - It needs its paper derivation first (FORMULA-FIRST).
   - It needs a working bind-fraction gauge: bind as `qw = qcap` with quinn window-blocked, not the post-ack in_flight test used here.
   - Register the combined change on off-Bulk stages with H23/H24/D4/R1 at n ≥ 6. The predictions in `delay-residual.md` §5 stand.
     - C alone meets the wire, A_x, hole, R and burst clauses on H23/H24, and the goodput clause on all four rows.
     - On D4/R1 under C, the hold R (43–45 ms against ≤ 25), the hole mean (32–34 against ≤ 30) and the burst share (0.20–0.24 against ≤ 0.10) miss, while A_x is met (25 ms). By `delay-residual.md` §5's own rule, that makes the reorder hold on unlimited rows its own finding: placement or reordering with the wire queue gone. The intake law will not touch it.
   - It reverses the recorded Q-S5 give-up, which needs the owner's word. Two things changed:
     - The premise ("wire queue ≤ b̂·m̂ + A ≈ 12 ms") held on c2/c8 (§2) and fails here.
     - W1.2 A's cost (`w1-who-limits.md` at `ed4e3405`, §A: −8.5 % for A(q), −1.9 % measured for A(c)) is a different brake in a different regime. It is a store-occupancy brake with 3–5 ms of headroom over an 11 ms RTprop at 100 Mbit/s, where ms-scale host timing eats the margin. The cap here leaves 0.25 BDP + 4 MTU, 10–20 ms on 40/80 ms legs, and costs about 0 %.
   - So the c2 cost is not refuted. The cap must be measured at c2/c8 before registering, and the trade stated per regime.
   - The ramp after idle (§4.3) needs a start allowance in the law.
2. **Fix bugs as separate fix branches, each with its own red test and gauge.** They are not the latency fix.
   - (a) The Startup growth floor `acked_bytes < init_cwnd` with a 240 kB IW gives 2×IW = 4.8 BDP here. Use Linux's `delivered < TCP_INIT_CWND`, or a smaller IW. This is a defect finding (MD 17/18) for the K10 ledger row.
   - (b) Startup's `+ excess_acked` (v1 adds aggregation only after full_bw).
   - (c) k2min: it removed the over-read on the VM (b̂/link 0.98–1.08), but it failed its registered sim rule earlier (`bbrrs-overread-cause.md` §6.4) and two cc_sim tests. It needs a fresh registration before it could ship.
   - None of these moves ping on D4/R1, and (a)+(b) only help the held rows partly. Under the cap they matter less: the cap bounds W in any mode.
3. **Do not treat the hand-off gate as the Startup cause.** The rounds are app-limited because the paced source is below the window, not because the gate starves quinn (hand_bind ≈ 0 on held rows).
4. **For 0.1:** the latency fix is the cap plus the intake law, built and measured together. The cap alone fixes paced sources up to the tunnel's capacity (H22–H25). Past capacity, held (H26/H27) and unlimited (D4/R1), it moves the queue into the intake, which is worse at p50.

## 7. Open

- The cap's goodput was measured on one rig (20/10 Mbit/s, 40/80 ms). Check it at c2/c8 (short RTT, where m̂ noise is larger relative to RTprop) and on AS/LR before registering.
- Under C, p1 stays in Startup on held rows (it is app-limited at 0.98–1.00 because placement favours p0). That is harmless under the cap, but the window then follows the Startup law below the cap.
- The 30–70 ms per path of forward A_x on D4/R1 under M is still unlocated between staging and the receiver's owner (§4.5). A sender-side wire stamp is needed to seat it. It vanishes under the cap, so it does not change the decision.
- The D4/R1 reorder hold under the cap (R 43–45 ms, holes 32–34 ms) is its own finding (§6.1).
- The roadmap nodes (`cc-defect-bbrrs-app-limited`, `cc-defect-bbrrs-bhat-overread`) were not updated by this work.
