# quinn-rttmin: why quinn's `rtt.min()` reads below propagation on c1d rows (diagnosis; 2026-12-03)

Node `meas-defect-quinn-rttmin-below-prop`, track meas. Host only: quinn source and stored VM rows. No engine
change, no VM, no build.

Inputs:
- the finding, `store-holding-time.md` §2.2 (`qmin.py`);
- rows `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz` (plan 69c, arms BASE and CAND) and
  `docs/l1-raw/hoff69/69b/k/diag-ld.tgz` (plan 69b, arms R4 and G).

quinn is quinn 0.11.9 / quinn-proto 0.11.14 (Cargo.lock). `Q:` means quinn-proto `src/`, `QE:` means quinn
`src/`. Tags: **[code]** read in source, **[rows]** read in the stored rows, **[inferred]** neither.
Scripts and outputs are in `quinn-rttmin/` (§8).

## 0. Result

**Cause: quinn's receive stamp is early.** quinn's RTT sample is the endpoint driver's poll stamp minus the send
stamp. The stamp is taken before the socket is drained, so it can precede the ACK's arrival. `rtt.min()` is a
lifetime minimum, so one early stamp latches for the whole connection.
- **[rows]** On the same rows, the same connection and the same send stamps, bbr_rs's minimum reads 2.11–2.24 ms
  at c1 and is never below the floor on any of 108 path-rows (72 rows). bbr_rs reads its own clock when the ACK is processed.
  quinn's minimum is below 2 ms on 23 of 24 c1d and 2 of 12 c1s path-rows.
  - The two minima share the connection, the clock and quinn's send stamps. They differ only in the receive time.
  - This rules out a send-stamp or per-path clock fault and leaves the receive stamp.
  - The stamp was early by at least 2 ms − qmin: up to 1.88 ms on the 0.12 ms row, and a whole RTT on the
    0.00 ms row, whose raw reading is `qmin_us=0`, a sample under 1 µs (§1).
- **[code]** It is not ack-delay subtraction: `min` takes the raw sample (`Q:connection/paths.rs:332`).
- **[code]** It is not our reporting: the gauge copies `rtt.min()` unchanged. It is read one ACK event late, so
  it can only read high.
- **[rows]** It is not path migration: a reset would raise the minimum to the 333 ms initial RTT, and no row's
  minimum ever rises.
- **[inferred]** Why the stamp is milliseconds old on the VM is not measured. A stall of the endpoint driver
  between its stamp and its read is the candidate (§4).

**Reader: quinn's BBR, main's default substrate (ledger K09).** Its m̂ is this value. No other engine law reads
it, and under bbr_rs it is a gauge only (§5). Ledger: new row **K16** (DISHONEST-INPUT). K09 now depends on it.

## 1. The sample, from the code

```
sample  =  max(0, τ_poll − s_L)                                   Q:connection/mod.rs:1521, :4005–4007
min     =  min(min, sample)   over the connection's life          Q:connection/paths.rs:332 (first sample :350)
```

| symbol | provenance |
|---|---|
| τ_poll | the `now` of the ACK's datagram event. The endpoint driver takes it once per poll (`QE:endpoint.rs:372`), before it drains the socket (`:494–507`, `poll_socket` `:768–855`). It is passed unchanged into the connection event (`Q:endpoint.rs:157–158`, `Q:connection/mod.rs:1092–1100`) [code] |
| s_L | `time_sent` of the largest newly acked packet (`Q:connection/mod.rs:1452–1457`). It is the connection driver's `now`, taken before the packet is built (`QE:connection.rs:996`, `Q:connection/packet_builder.rs:208`), so s_L ≤ the wire send time [code] |
| max(0, ·) | `instant_saturating_sub`: a stamp older than the send gives exactly 0 [code] |
| min | no ack-delay term. The ack delay enters only the smoothed RTT (`paths.rs:335–339`). There is no expiry. `PathData::reset` (`paths.rs:143`) re-creates the estimator at `initial_rtt` (333 ms, quinn's default, `Q:config/transport.rs:373`; the engine sets no `initial_rtt`) [code] |

A sample below the physical RTT R needs τ_poll < arrival − (R − sample). On a c1 path with R ≥ 2 ms, a reading
of q means the stamp preceded the ACK's arrival by at least 2 ms − q. A reading of 0 µs means it was no later than
about the **send** of the acked packet: early by a whole RTT.

## 2. The reporting path

- `[QCC] … qmin_us=` is printed by `net/diag.rs:976–1000` from `Qcc::token` (`transport/bbr_rs.rs:2014–2024`).
- `Qcc::quinn_min_us` = `quinn_min_rtt.as_micros()` (`bbr_rs.rs:1310`).
- `quinn_min_rtt` is set from the `rtt.min()` argument of each `on_ack` (`bbr_rs.rs:1777` → `:891`). No arithmetic.
- quinn calls `on_ack` (`Q:connection/mod.rs:1592`, inside the loop at `:1477–1501`) **before** `rtt.update` for
  the same ACK (`:1522`). So the gauge holds the minimum as of the previous ACK event: it can lag high, never low.
- The owner takes the read at its next snapshot (`io_owner.rs:1655–1662`), so a value is one tick old.
- Only `RWM_QUIC_CC=bbr_rs` rows print `[QCC]`. Main's quinn BBR rows carry no reading of `rtt.min()`.

`qrt_us` on the same line is bbr_rs's m̂: the minimum of r_e = a_e − max s_k. a_e is read with `clk()` at the
first callback of the ACK event (`bbr_rs.rs:875–886`), so a_e ≥ the datagram's socket arrival. s_k is the same
quinn send stamp. This is paper §8.4's claim "r_e never reads below the path's RTT". No c1 row enters ProbeRtt
(`probertt_entries=0` on all 36 c1 path-rows), so qrt is the row's lifetime minimum of r_e.

## 3. Evidence on the stored rows

`qmin_qrt.py` reads every `[QCC]` line of the 72 bbr_rs rows, 108 path-rows (69c g3 CAND, 48 rows over four cells; 69b k R4 and G,
24 rows at c2 and c8; the output's `total:` line).
The floor is netem's 2(D − J). min / median / max are over path-rows, using each row's final qmin and its lowest
logged qrt [rows]:

| cell, leg | path-rows | qmin < floor | qrt < floor | qmin (ms) | qrt (ms) | median qrt − qmin |
|---|---|---|---|---|---|---|
| c2 | 24 | 0 | 0 | 5.18 / 6.83 / 9.14 | 5.22 / 6.91 / 9.16 | 0.05 ms |
| c8 leg 0 | 24 | 0 | 0 | 5.12 / 6.08 / 8.20 | 5.16 / 6.12 / 8.22 | 0.04 ms |
| c8 leg 1 | 24 | 0 | 0 | 31.8 / 33.7 / 36.9 | 31.9 / 33.7 / 36.9 | 0.04 ms |
| c1s | 12 | 2 | 0 | 1.73 / 2.13 / 2.18 | 2.14 / 2.19 / 2.24 | 0.07 ms |
| c1d leg 0 | 12 | 11 | 0 | 0.12 / 1.47 / 2.06 | 2.11 / 2.16 / 2.18 | 0.68 ms |
| c1d leg 1 | 12 | 12 | 0 | 0.00 / 1.42 / 1.92 | 2.12 / 2.14 / 2.17 | 1.10 ms |

The finding's questions, answered from the rows:

1. **Only on multipath rows?** No. c1s, a single path, has 2 of 12 [rows]. c1d is far worse, but that is one cell
   against one. c8 is also two-path and has none: its 5 ms leg would need an early stamp of more than 1 ms, at a
   tenth of c1's packet rate. c1d runs about 2.27 client cores against c1s's 1.67, at similar goodput (medians 824 and
   845 Mbit/s, §D of the output) [rows]. Each path has its own quinn endpoint and driver (`io_owner.rs:1011–1029`
   `bind_endpoint`) [code].
2. **Only after path migration?** No. A lifetime minimum only falls, except at a path reset, which raises it to
   333 ms. Across 108 path-rows and all ticks, qmin rises 0 times [rows].
3. **Only when ack_delay is large?** Ack delay cannot enter `min` [code]. The rows do not log it, so this cannot be
   tested on them.
4. **Only at certain ticks?** No. 37 ticks bring a new sub-floor value: 36 at c1d and 1 at c1s. They fall at
   0.8–3.8 s (median 2.0 s), in Startup (10) and ProbeBw (27). They are not a start-up transient [rows].
   - On c1d, no two paths of one row drop in the same 0.25 s tick: 0 of 36, against 1.8 expected if the drop ticks
     were independent.
   - This is consistent with a stall of one path's driver rather than of the whole host. It is weak evidence:
     P(0 | 1.8) ≈ 0.17 [rows / inferred].

The gap column is also consistent with the mechanism: qrt − qmin is a few tens of µs wherever the reading is
sane. Those are ordinary processing delays between the poll stamp and the ACK event. It is large only where the
stamp was badly early.

## 4. Why the stamp is milliseconds old [inferred]

- The drain after the stamp is meant to last about `RECV_TIME_BOUND` = 50 µs (`QE:lib.rs:136`).
- The `WorkLimiter` checks time only in its measure cycles. In `HistoricData` mode it counts items
  (`QE:work_limiter.rs:63`). That bounds the work, not the time.
- A preemption of the driver's thread between the stamp and a `recvmmsg` stretches the window by the preemption.
  Paper §8.4 and status §47 already infer this.
- The rows give lower bounds on the stamp's age (2 ms − qmin, up to a whole RTT) but no direct measurement.
  Nothing logs τ_poll beside a fresh clock.
- **Direct measurement (proposed, not built):** in `bbr_rs::ack()` both a_e and quinn's `now` are in hand.
  max(a_e − now) per tick on the `[QCC]` line would measure the stamp's age per ACK event, under bbr_rs only.

## 5. Readers of `rtt.min()`

| reader | where | what it gets | on main? |
|---|---|---|---|
| quinn BBR's m̂ (ledger K09) | `Q:congestion/bbr/mod.rs:410–411`: m̂ := `rtt.min()` when lower, or on its 10 s expiry, which re-reads the same lifetime value | the latched value; see the formulas below | **yes, the default substrate** (`transport/quic.rs:79–82`, `RWM_QUIC_CC` unset = bbr) |
| bbr_rs `quinn_min_rtt` | `transport/bbr_rs.rs:891` | the gauge `qmin_us` only (`:778–780`, "never read by the law") | candidate arm only |
| bbr_rs `Rev::minrtt` | `bbr_rs.rs:898–900` | m̂ := `rtt.min()`, a reversion switch for the `bbrrs-std` experiment | `#[cfg(test)]` only |
| ns bench | `transport/cc_sim.rs:1742` | asserts that the captured minimum is ≥ 500 µs on the simulator | test only |
| qlog `MetricsUpdated.min_rtt` | `Q:connection/paths.rs:188` | export only | not read by the engine |

How quinn BBR uses m̂ [code] (b̂ is its bandwidth estimate, g the gain):

```
W_target   =  max(g · b̂ · m̂, min_window)   (= init_cwnd when g · b̂ · m̂ rounds to 0)   bbr/mod.rs:263–273
W_ProbeRtt =  W_target at g = 0.75                                                      :275–281, :484–487
gain cycle advances after  now − cycle_start > m̂                                         :158–163
initial pacing rate  =  init_cwnd / m̂   (once)                                          :296–299
```

- The window model scales with m̂ / R. A c1d reading of 0.12 ms on a 2.1 ms path is 0.057 of the true pipe.
  A reading of 0 falls back to `init_cwnd` [code + rows; the effect on main is inferred].
- Status §47 measured this collapse on a long main c1s row: ProbeRtt at `min_window` = 5 808 B.
- The stored main-arm rows here (69c g3 BASE) are about 4 s long. That is before quinn BBR's first ProbeRtt at
  10 s, so they cannot show it. This node does not measure the effect on main.

**Not `rtt.min()`, but the same stamp [inferred, unmeasured]:**
- quinn's smoothed RTT (`rtt.get()`) takes the same early samples, as `latest`, through its EWMA.
- Once `min` latches low, the RFC 9002 guard `min + ack_delay ≤ latest` (`paths.rs:335`) holds on almost every
  sample. The peer's ack delay is then subtracted from nearly all of them.
- The engine reads this field through `PathView::rtt()` (`io_owner.rs:475`, published at `:1645`, `:1666`): in the
  hand-off gate's `srtt_us` (`net/hoff.rs:561`, `:580`; experiment arm `RWM_HOFF_GATE`) and as Copa's wire signal
  under `RWM_COPA_WIRE` (off by default).
- quinn itself paces at 1.25·W/srtt and sets its PTO from this field.
- The size of this effect is not measured here.

**Laws that must not adopt it:**
- E03's fix candidates list "quinn's wire `rtt.min()`" as the store's RTprop. At c1d it is impossible on 23 of 24
  path-rows.
- `store-holding-time.md` already scores it only as a floor statistic. This rules it out as an anchor at c1.

## 6. Ledger

- **New row K16**, quinn `rtt.min()` (substrate input):
  - verdict DISHONEST-INPUT, P1;
  - reach: the default path through K09;
  - fix: replace the reader (bbr_rs's event clock, K10) and keep `rtt.min()` out of every engine law; the
    stamp-age gauge is owed.
- **K09** gains `depends_on: [K16]` and a dated evidence note. Its verdict is unchanged.
- Re-rendered: `render.py --check` and `tools/ci/ledger_check.py` pass.

## 7. What pins the mechanism

The simulator already pins it under `#[cfg(test)]`, in `transport/cc_sim.rs`. Its stale-poll model is §47's
mechanism: a poll stamped τ drains until τ + L.
- `quinn_bbr_min_rtt_under_reads_under_stale_stamps`: quinn's minimum latches in (0, 1 ms) on a 2.1 ms path.
- `bbr_rs_min_rtt_never_reads_below_the_path`: m̂ ≥ 2 ms under the same stale stamps.
- Neither was re-run here. No engine source changed, and the release binary is unchanged.
- This node adds the VM rows' agreement with them (§3): the sim's mechanism and its immunity both hold on stored
  VM rows.

## 8. Reproduce

Unpack `g3/` ← `docs/l1-raw/bbrrs69c/69c1/g3/diag-ld.tgz` and `k/` ← `docs/l1-raw/hoff69/69b/k/diag-ld.tgz` under
one root, then:

| script | output | reads |
|---|---|---|
| `qmin_qrt.py <root>` | `qmin_qrt.out` | §A per c1 path-row; §B the table of §3; §C every sub-floor drop tick, its mode and the same-tick count; §D deficit against goodput and client cores |
