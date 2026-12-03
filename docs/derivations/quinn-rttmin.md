# quinn-rttmin: why quinn's `rtt.min()` reads below propagation on c1d rows (diagnosis; 2026-12-03)

Node `meas-defect-quinn-rttmin-below-prop`, track meas. Host only: quinn source and stored VM rows. No engine
behaviour change, no VM, no build. One doc comment in `transport/bbr_rs.rs` is corrected (§5); the release
binary is unchanged.

Inputs:
- the finding, `store-holding-time.md` §2.2 (`qmin.py`);
- rows `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz` (plan 69c, arms BASE and CAND) and
  `docs/l1-raw/hoff69/69b/k/diag-ld.tgz` (plan 69b, arms R4 and G).

quinn is quinn 0.11.9 / quinn-proto 0.11.14 (Cargo.lock). `Q:` means quinn-proto `src/`, `QE:` means quinn
`src/`. Tags: **[code]** read in source, **[rows]** read in the stored rows, **[inferred]** neither.
Scripts and outputs are in `quinn-rttmin/` (§9).

## 0. Result

**Cause: quinn's receive stamp is early.** quinn's RTT sample is the endpoint driver's poll stamp minus the send
stamp. The stamp is taken before the socket is drained, so it can precede the ACK's arrival. `rtt.min()` is a
lifetime minimum, so one early stamp latches for the whole connection.

**The closing argument:**
- **[code]** The send stamp is never late. It is the connection driver's `now`, taken before the packet is
  built (`QE:connection.rs:996`, `Q:connection/packet_builder.rs:208`), so it is at or before the wire send.
- **[code]** The floor is real: c1 is netem `1gbit 1 0` (`tools/l1/lib.sh:181`), 1 ms each way, no jitter, so
  every physical RTT is at least 2 ms.
- So a sample below 2 ms forces the poll stamp before the ACK's arrival, by at least 2 ms − sample.
- **[rows]** The bbr_rs rows are the control:
  - bbr_rs's own minimum reads its clock when the ACK is processed, on the same connections, the same clock and
    quinn's same send stamps.
  - It reads 2.11–2.24 ms at c1 and is never below the floor on any of 108 path-rows (72 rows).
  - That confirms the floor and that the send stamps are not late.
  - quinn's minimum on the same lines is below 2 ms on 23 of 24 c1d and 2 of 12 c1s path-rows.
- On c1 the stamp was early by at least 2 ms − qmin: up to 1.88 ms on the 0.12 ms row. One row reads
  `qmin_us=0`, a sample under 1 µs: early by a whole RTT (§1).

**What it is not:**
- **[code]** Not ack-delay subtraction: `min` takes the raw sample (`Q:connection/paths.rs:332`).
- **[code]** Not our reporting: the gauge copies `rtt.min()` unchanged. It is read one ACK event late, so it can
  only read high.
- **[rows]** Not path migration: a reset would raise the minimum to the 333 ms initial RTT, and no row's minimum
  ever rises.
- **[inferred]** Why the stamp is milliseconds old on the VM is not measured. A stall of the endpoint driver
  between its stamp and its read is the candidate (§4).

**Scope:**
- All 108 path-rows are bbr_rs-arm rows, because only that arm prints `rtt.min()`.
- On main the value is inferred, not measured. Main uses the same quinn estimator and stamp at similar client
  load: c1d 2.13 cores on main against 2.27 on bbr_rs, c1s 1.57 against 1.67 (`main_arm.out`) [rows].

**Reader: quinn's BBR, main's default substrate (ledger K09).** Its m̂ is this value on every ACK. No other
engine law reads it, and under bbr_rs it is a gauge only (§5). Ledger: new row **K16** (DISHONEST-INPUT). K09
depends on it, and K14 and E03 point to it (§7).

## 1. The sample, from the code

```
sample  =  max(0, τ_poll − s_L)                                   Q:connection/mod.rs:1521, :4005–4007
min     =  min(min, sample)   over the connection's life          Q:connection/paths.rs:332 (first sample :350)
```

| symbol | provenance |
|---|---|
| τ_poll | the `now` of the ACK's datagram event. The endpoint driver takes it once per poll (`QE:endpoint.rs:372`), before it drains the socket (`:494–507`, `poll_socket` `:768–855`). It is passed unchanged into the connection event (`Q:endpoint.rs:157–158`, `Q:connection/mod.rs:1092–1100`) [code] |
| s_L | `time_sent` of the ACK's largest acknowledged packet, taken only when that largest is new (`Q:connection/mod.rs:1447–1457`); the sample is taken if any newly acked packet was ack-eliciting, even when the largest was not (`:1512–1522`). s_L is the connection driver's `now`, taken before the packet is built, so s_L ≤ the wire send time [code] |
| max(0, ·) | `instant_saturating_sub`: a stamp older than the send gives exactly 0 [code] |
| min | no ack-delay term. The ack delay enters only the smoothed RTT (`paths.rs:335–339`). There is no expiry. `PathData::reset` (`paths.rs:143`) re-creates the estimator at `initial_rtt` (333 ms, quinn's default, `Q:config/transport.rs:373`; the engine sets no `initial_rtt`) [code] |

A sample below the physical RTT R needs τ_poll < arrival − (R − sample). On a c1 path with R ≥ 2 ms, a reading
of q means the stamp preceded the ACK's arrival by at least 2 ms − q. A reading of 0 µs means it was no later than
about the **send** of the acked packet: early by a whole RTT.

## 2. The reporting path, and the control

- `[QCC] … qmin_us=` is printed by `net/diag.rs:976–1000` from `Qcc::token` (`transport/bbr_rs.rs:2014–2024`).
- `Qcc::quinn_min_us` = `quinn_min_rtt.as_micros()` (`bbr_rs.rs:1310`).
- `quinn_min_rtt` is set from the `rtt.min()` argument of each `on_ack` (`bbr_rs.rs:1777` → `:891`). No arithmetic.
- quinn calls `on_ack` (`Q:connection/mod.rs:1592`, inside the loop at `:1477–1501`) **before** `rtt.update` for
  the same ACK (`:1522`). So the gauge holds the minimum as of the previous ACK event: it can lag high, never low.
- The owner takes the read at its next snapshot (`transport/io_owner.rs:1655–1662`), so a value is one tick old.
- Only `RWM_QUIC_CC=bbr_rs` rows print `[QCC]`. Main's quinn BBR rows carry no reading of `rtt.min()`.

**`qrt_us`, the control.** It is on the same line: bbr_rs's m̂, the minimum of r_e = a_e − max s_k.
- a_e is read with `clk()` at the first callback of the ACK event (`bbr_rs.rs:875–886`). So a_e ≥ the datagram's
  socket arrival.
- It is not quinn's sample with a different clock. It differs in two more ways [code]:
  - bbr_rs samples every ACK event that acknowledges an ack-eliciting packet. quinn calls `on_ack` only for those
    packets, on a validated path (`Q:connection/mod.rs:1587–1598`). quinn's own sample also requires the ACK's
    largest to be new.
  - Its send term is the **maximum** stamp over the event's ack-eliciting packets (`bbr_rs.rs:875–886`, `:1809`),
    not the largest packet's stamp.
- Neither difference can move a sample below the physical RTT. Both minima are bounded by the same floor
  argument, and only the receive term distinguishes the impossible readings.
- **[rows]** qrt is the row's lifetime minimum of r_e at c1: no c1 path-row enters ProbeRtt (`probertt_entries=0`
  on all 36).
- **[rows]** The control holds on every row (`controls:` line of `qmin_qrt.out`):
  - final qmin ≤ lowest qrt on 108 of 108 path-rows;
  - no tick reads qrt = 0;
  - the cumulative acked bytes `qab` never fall, so one controller instance covers each row.

## 3. Evidence on the stored rows

`qmin_qrt.py` reads every `[QCC]` line of the 72 bbr_rs rows, 108 path-rows:
- 69c g3 CAND, 48 rows over four cells;
- 69b k R4 and G, 24 rows at c2 and c8;
- the counts are the output's `total:` line.

The floor is netem's 2(D − J). min / median / max are over path-rows, using each row's final qmin and its lowest
logged qrt [rows]:

| cell, leg | path-rows | qmin < floor | qrt < floor | qmin (ms) | qrt (ms) | qrt − qmin, median / max |
|---|---|---|---|---|---|---|
| c2 | 24 | 0 | 0 | 5.18 / 6.83 / 9.14 | 5.22 / 6.91 / 9.16 | 0.05 / 0.34 ms |
| c8 leg 0 | 24 | 0 | 0 | 5.12 / 6.08 / 8.20 | 5.16 / 6.12 / 8.22 | 0.04 / 0.17 ms |
| c8 leg 1 | 24 | 0 | 0 | 31.8 / 33.7 / 36.9 | 31.9 / 33.7 / 36.9 | 0.04 / 0.63 ms |
| c1s | 12 | 2 | 0 | 1.73 / 2.13 / 2.18 | 2.14 / 2.19 / 2.24 | 0.07 / 0.43 ms |
| c1d leg 0 | 12 | 11 | 0 | 0.12 / 1.47 / 2.06 | 2.11 / 2.16 / 2.18 | 0.68 / 2.05 ms |
| c1d leg 1 | 12 | 12 | 0 | 0.00 / 1.42 / 1.92 | 2.12 / 2.14 / 2.17 | 1.10 / 2.15 ms |

- quinn's minimum is never below the floor at c2 or c8, but early stamps occur there too: qrt − qmin reaches
  0.34 ms at c2 and 0.63 ms on c8's slow leg.
- The floor hides them because those paths' RTT exceeds 2(D − J) by more than the early stamp.

The finding's questions, answered from the rows:

1. **Only on multipath rows?** No.
   - c1s, a single path, has 2 of 12 [rows]. c1d is far worse, but that is one cell against one.
   - c8 is also two-path, and its minimum is never below the floor (above).
   - c1d runs about 2.27 client cores against c1s's 1.67, at similar goodput (medians 824 and 845 Mbit/s, §D of
     the output) [rows].
   - Each path has its own quinn endpoint and driver (`transport/io_owner.rs:1011–1029` `bind_endpoint`) [code].
2. **Only after path migration?** No.
   - A lifetime minimum only falls, except at a path reset, which raises it to 333 ms.
   - Across 108 path-rows and all ticks, qmin rises 0 times [rows].
3. **Only when ack_delay is large?** Ack delay cannot enter `min` [code]. The rows do not log it, so this cannot be
   tested on them.
4. **Only at certain ticks?** No. 39 ticks bring a new sub-floor value [rows]:
   - 37 at c1d and 2 at c1s;
   - from the first logged tick (0.5 s; a series already below the floor there counts as a drop) to 3.8 s,
     median 2.0 s;
   - in Startup (12) and ProbeBw (27).
   - On c1d, no two paths of one row drop in the same 0.25 s tick: 0 of 37, against 1.9 expected if the drop ticks
     were independent.
   - That is consistent with a stall of one path's driver rather than of the whole host. It is weak evidence:
     P(0 | 1.9) ≈ 0.15 [rows / inferred].

Where the reading is sane, qrt − qmin is a few tens of µs: the processing between the poll stamp and the ACK event
(plus the sampling differences of §2). It is large only where the stamp was badly early.

## 4. Why the stamp is milliseconds old [inferred]

- The drain after the stamp is meant to last about `RECV_TIME_BOUND` = 50 µs (`QE:lib.rs:136`).
- The `WorkLimiter` checks time only in its measure cycles. In `HistoricData` mode it counts items
  (`QE:work_limiter.rs:63`). That bounds the work, not the time.
- A preemption of the driver's thread between the stamp and a `recvmmsg` stretches the window by the preemption.
  Paper §8.4 and status §47 already infer this.
- The rows give lower bounds on the stamp's age (2 ms − qmin, up to a whole RTT), but no direct measurement.
- **Paper §8.4 is partly stale** (`fec-arq-model.md:4091`, "The skew itself has no direct measurement"). These rows
  give per-row lower bounds on it: up to 1.88 ms, and a whole RTT on one row. The paper is not edited here.

## 5. Readers of `rtt.min()`

| reader | where | what it gets | on main? |
|---|---|---|---|
| quinn BBR's m̂ (ledger K09) | `Q:congestion/bbr/mod.rs:410–411`: on every ACK, m̂ := `rtt.min()` when it is lower, or on m̂'s 10 s expiry (which re-reads the same lifetime value) | the latched value; see the formulas below | **yes, the default substrate** (`transport/quic.rs:79–82`, `RWM_QUIC_CC` unset = bbr) |
| bbr_rs `quinn_min_rtt` | `transport/bbr_rs.rs:891` | the gauge `qmin_us` only (`:778–780`, "never read by the law") | candidate arm only |
| bbr_rs `Rev::minrtt` | `bbr_rs.rs:898–900` | m̂ := `rtt.min()`, a reversion switch for the `bbrrs-std` experiment | `#[cfg(test)]` only |
| ns bench | `transport/cc_sim.rs:1742` | asserts that the captured minimum is ≥ 500 µs on the simulator | test only |
| qlog `MetricsUpdated.min_rtt` | `Q:connection/paths.rs:188` | export only | not read by the engine |

The doc comment of bbr_rs's rate sampler (`bbr_rs.rs:340`) named `rtt.min()` as its caller's guard. The call site
(`:889`) passes the controller's own m̂. The comment is corrected on this branch; the change is comment-only, so
the release binary is unchanged.

How quinn BBR uses m̂ [code] (b̂ is its bandwidth estimate, g the gain, h the max ack height):

```
W_target   =  max(g · b̂ · m̂, min_window)   (= init_cwnd when g · b̂ · m̂ rounds to 0)   bbr/mod.rs:263–273
cwnd       =  min(W_target + h, cwnd + acked)     at full bandwidth, outside ProbeRtt     :308–328
W_ProbeRtt =  W_target at g = 0.75   (no h)                                             :275–281, :484–487
gain cycle advances after  now − cycle_start > m̂                                         :158–163
initial pacing rate  =  init_cwnd / m̂   (once)                                          :296–299
```

**What this means for main:**
- The effect does not wait for ProbeRtt: m̂ is copied from `rtt.min()` on every ACK, and at full bandwidth the
  window is pulled toward g·b̂·m̂ + h.
- It is also not a fixed fraction of the pipe. h and b̂'s over-read on the VM (K14, ≥ 2.1 × the link) act in the
  other direction. So a 0.12 ms reading on a 2.1 ms path is **not** a ProbeBw prediction of 0.057 × the BDP.
- Only ProbeRtt, 0.75·b̂·m̂ with no h, exposes m̂ alone. Status §47 measured it on a long main c1s row: ProbeRtt
  at `min_window` = 5 808 B at the 10 s marks.

**What the stored main rows show [rows]** (`main_arm.py`, 69c g3 BASE): they print quinn's window, not m̂.
- The minimum `qcwnd` at t ≥ 1.5 s is 192–834 kB on the 24 c1d path-rows. The only tick below 250 kB is 192 kB.
- On c1s the median is 492 kB. One row reads 17.6 kB at its last tick (s7-r5, t = 4.3 s), with 5 congestion
  events in that tick; its cause is not examined here.
- The rows are about 4 s long, before quinn BBR's first ProbeRtt. So they neither show nor exclude a latched m̂ on
  main.

**Not `rtt.min()`, but the same stamp [inferred, unmeasured]:**
- quinn's smoothed RTT (`rtt.get()`) takes the same early samples, as `latest`, through its EWMA.
- Once `min` latches low, the RFC 9002 guard `min + ack_delay ≤ latest` (`paths.rs:335`) holds on almost every
  sample. The peer's ack delay is then subtracted from nearly all of them.
- The engine reads this field through `PathView::rtt()` (`transport/io_owner.rs:475`, published at `:1645`,
  `:1666`):
  - in the hand-off gate's `srtt_us` (`net/hoff.rs:561`, `:580`; experiment arm `RWM_HOFF_GATE`);
  - as Copa's wire signal under `RWM_COPA_WIRE` (off by default).
- quinn itself paces at 1.25·W/srtt and sets its PTO from this field.
- The size of this effect is not measured here.

**Laws that must not adopt it:**
- E03's fix candidates listed "quinn's wire `rtt.min()`" as the store's RTprop. That candidate is struck in the
  ledger, pointing to K16.
- `store-holding-time.md` already scores it only as a floor statistic. This rules it out as an anchor at c1.

## 6. Follow-ups (proposed, not built)

1. **Stamp age.** First try what exists:
   - Run the deep runtime observer, `RWM_RTOBS=2`, and read its `[TASK] task=qep-client-p<k>` line (`task_obs.rs:445–470`; name corrected 2026-12-03, quinn-stamp-main.md).
     It gives `max_poll_us`, `long_polls`, and `asl_inv_us` / `asl_none_us`: time inside one endpoint-driver poll,
     and involuntary or unattributed off-CPU time.
   - An early stamp needs a long poll, so this bounds the mechanism with no new code.
   - A new max(a_e − `now`) gauge in `bbr_rs::ack()` would only be an upper bound: a_e also includes the
     connection task's processing. It would also change the binary.
2. **Effect on main.** Screen the stored main-arm c1 rows longer than 10 s on the host before any VM time.
   - Read quinn's ProbeRtt window per path at each 10 s mark, where it is 0.75·b̂·m̂ with no ack-height term.
   - That turns into an implied m̂, given b̂'s over-read bound from K14.
   - Over status §47's single long c1s row (5 808 B at the marks), this adds:
     - c1d;
     - a count across rows;
     - a check that the implied m̂ sits below propagation, as the bbr_rs rows' qmin does.

## 7. Ledger

- **New row K16**, quinn `rtt.min()` (substrate input):
  - verdict DISHONEST-INPUT, P1;
  - reach: the default path through K09, measured on bbr_rs-arm rows only, with main inferred;
  - fix: replace the reader (bbr_rs's event clock, K10) and keep `rtt.min()` out of every engine law.
- **K09** depends on K16. Its dated note now states that the effect does not wait for ProbeRtt, and that main rows
  print no m̂ (§5).
- **K14** points to K16: both factors of b̂·m̂ are set by poll-stamp extremes.
- **E03**'s `rtt.min()` candidate is struck, dated, pointing to K16.
- Re-rendered: `render.py --check` and `tools/ci/ledger_check.py` pass.

## 8. What pins the mechanism

The simulator already pins it under `#[cfg(test)]`, in `transport/cc_sim.rs`. Its stale-poll model is §47's
mechanism: a poll stamped τ drains until τ + L.
- `quinn_bbr_min_rtt_under_reads_under_stale_stamps`: quinn's minimum latches in (0, 1 ms) on a 2.1 ms path.
- `bbr_rs_min_rtt_never_reads_below_the_path`: m̂ ≥ 2 ms under the same stale stamps.
- Neither was re-run here.
- This node adds the VM rows' agreement with both (§3): the sim's mechanism and bbr_rs's immunity hold on stored
  VM rows.

## 9. Reproduce

Unpack `g3/` ← `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz` and `k/` ← `docs/l1-raw/hoff69/69b/k/diag-ld.tgz` under
one root, then:

| script | output | reads |
|---|---|---|
| `qmin_qrt.py <root>` | `qmin_qrt.out` | §A per c1 path-row; §B the table of §3, the controls and the totals; §C every sub-floor drop tick, its mode and the same-tick count; §D deficit against goodput and client cores |
| `main_arm.py <root>` | `main_arm.out` | main's arm (BASE) beside CAND on c1: min `qcwnd` at t ≥ 1.5 s per path-row, ticks below 250 kB with their congestion-event count, client cores |
