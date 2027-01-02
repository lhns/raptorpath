# Changelog

## 0.3.0 - 2027-01-02

Same scope as 0.2.0: the Linux tunnel and `perf` over up to two paths; see
[`docs/known-limits.md`](docs/known-limits.md). Both ends must run 0.3.0: the wire
version is 14 and a peer on another version is refused.

### Added

- Wire protocol version 13: each framed packet carries its inner flow's stamp, so
  delivery order is kept per inner flow (ADR-0096). Version 12 peers are refused.
- Wire protocol version 14: same layout as 13; version 13 peers, which ignore the
  give-up floor, are refused (ADR-0099).
- `order_hold_s`: how long the receiver holds a gap before releasing later
  packets of the same flow (ADR-0097). Every preset holds forever (in order,
  as before) except Realtime, which sets 0 and releases each packet as it
  arrives.
- `delivery_price`: the price of a late resend, past which a seq is given up and
  a floor tells the receiver to pass it (ADR-0098). Unitless on [0, inf]; inf
  (never give up) at Auto and Bulk.
- Realtime gives up late resends: its `delivery_price` is 124, so a lost packet
  whose resend would arrive later than 3.5x its stream's normal delay is given up
  (ADR-0099). On a long outage Realtime drops the late part instead of delaying
  everything behind it. `perf` objects stay at inf unless the config sets
  `delivery_price`. Measured on the VM rig (`docs/results/lambda-rt-vm-2.md`): in
  the outage row the whole-row delay moves ln -0.35 +-0.25 and the dark-window
  delay ln -0.64 +-0.13, at about 1.4 % more packets lost; steady Realtime rows
  are unchanged.
- The soak runs a Realtime leg and a paced UDP content stream beside the
  throughput flow (`tools/soak`).

### Removed

- The partial-delivery setting `window_reliable` (TOML) and `--window-reliable`
  (CLI) are gone with the experimental ρ < 1 code they selected (ADR-0098):
  setting either, to any value, is now a startup error that points to
  `delivery_price`. Every preset already delivered everything (ADR-0090), so a
  preset run behaves exactly as before. Delete the line from old configs,
  including `window_reliable = true` copied from the example config.
- `reorder_timeout_ms` and `reorder_max_size` are startup errors too: they only
  tuned the evicting reorder buffer of partial delivery, which is gone.

### Changed

- `[GIVEUP-L]` (`--diag 1`) prints one give-up-curve line per diag tick (at most
  4 per second) instead of one line per judged resend (about 17 MB per 2-minute
  loaded row before).
- On Linux the tunnel device is read and written on dedicated OS threads, not
  tokio tasks, so the kernel's TUN queue no longer overflows while the runtime
  is busy. Known limit: with no `--rate-limit`, Auto on fast links trades delay
  for speed ([`docs/known-limits.md`](docs/known-limits.md)).

### Fixed

- At a finite `delivery_price` a lost tail is given up in one tail-sweep fire
  instead of one packet per fire (each fire is 25-100 ms apart, so a long tail
  took tens of seconds). At the presets (`delivery_price` inf) nothing changes.
- `RWM_DIAG=1` no longer runs the in-flight expiry sweep on its diagnostic tick.
  The extra sweep released a silent (not yet dead) path's in-flight count every
  0.25 s, so during an outage the path was retried with live traffic eight
  times as often as without diagnostics. The soak runs with diagnostics, and its
  Realtime leg lost three pings in a row during an outage (a 4.1 s gap). Runs
  without `RWM_DIAG` are unchanged.

### Verified

- Whole-design proof of main `45d99d94` against v0.2.0 on the test VM
  (`docs/results/triangle-proof.md`, registration `reg-triangle-proof-frozen.md`):
  complete, 13 of 13 cells at their registered sample sizes, criterion 2 holds with
  a rate set for Realtime. Both Realtime cells win on U (+22.0 and +20.4 nats) with
  delay and ping inside their rails; all eight Auto and Bulk cells are SAME, WINS or
  DOMINATES; no cell loses or trades, and the family test (Holm, 36 tests) rejected
  none. Reported, not gated: Realtime on one path without a rate reads about twice
  v0.2.0's delay and ping (see known limits).
- Two-leg soak (Auto, then Realtime; 2 h each on the test VM, 5 single-path
  outages, 2 both-path outages, a client restart, a 600 packets/s UDP stream and a
  held 18 Mbit/s TCP flow per leg) of the release binary against the v0.2.0
  baseline, rule in `docs/results/reg-soak-0-3.md`, result in
  `docs/results/soak-0-3-resoak.md`. It passes the rule: every clause the
  baseline passed passes, file descriptors stay flat (15 to 15), and the memory
  tail after the last fault is within v0.2.0's recorded tails (largest +0.18 %
  against the bound +0.80 %). Single-path outage gaps are at most 2.2 s in both
  legs (baseline 2.9 s Auto, 2.3 s Realtime), both-path recovery at most 0.7 s,
  client restart 1.4 s, short transfers all complete (Auto p50 2.86 s against
  3.80 s; Realtime 1.32 s against 3.91 s), content delay p50 107 ms Auto and
  28 ms Realtime (baseline 130 and 89). The scorer's raw memory-growth clause
  fails in both legs, as it did for v0.2.0. Three readings were accepted by the
  owner as the design's price (known limits): Realtime delivers 99.43 % of the
  UDP stream against 99.80 %; a held TCP flow inside Realtime runs at 12.5
  against 17.8 Mbit/s; Realtime memory settles higher (server 38.3 MiB against
  23.5). An earlier soak of a candidate without the path-stall fix had one
  4.1 s gap at Realtime (`docs/results/soak-0-3.md`); it did not recur.

## 0.2.0 - 2026-12-23

Same scope as 0.1.0: the Linux tunnel and `perf` over up to two paths; see
[`docs/known-limits.md`](docs/known-limits.md).

### Changed

- Lower delay near capacity: our BBR's start-up window no longer grows on
  bursts of acknowledgements. On the test VM, ping under a load just below the
  tunnel's capacity fell by 28-38 % (346 -> 250 ms and 376 -> 234 ms), with no
  speed lost.
- Shorter stalls after a one-way outage: quinn-proto 0.11.19 sends
  acknowledgements inside data packets, so a sender with a full window no longer
  waits for a timeout probe once the peer is heard. On the test VM the mean stall
  after a one-way outage roughly halved (about 0.8 / 1.3 s before, 0.3 / 0.6 s
  after, for 2 s / 4 s outages; single runs still reach about 2.6 s, see the
  known limits).

### Fixed

- A client restarting while its old session is still being replaced no longer
  ends its engine: the server now sends its close before the handshake stream can
  finish, so the client always sees it and redials (it failed on 9 of 40 loaded
  runs before, none after).

### Verified

- 4 h soak on the test VM with the rate set: every soak criterion passes. All 11
  single-path outages resumed within 1.2-2.2 s, both-path outages within 2.5 s,
  short flows completed through every fault (p99 2.74 s outside faults), memory
  levels off near 18-21 MiB, no panics.

## 0.1.0 - 2026-12-18

First preview. Scope: the Linux tunnel and `perf` over up to two paths; see
[`docs/known-limits.md`](docs/known-limits.md).

### Changed

- The tunnel entrance keeps one queue per connection and drops early, so a ping
  or a call is not stuck behind a download. An optional `rate_limit_mbit`
  (`--rate-limit`, total or one number per path) caps what enters the tunnel;
  set it to about 0.95 of the tunnel's measured speed to keep latency low under
  a full-speed download (ADR-0094).
- A client starts once one path is up; missing paths keep redialling and join
  later (ADR-0089).
- Realtime defaults to full delivery like the other presets (ADR-0090) and no
  longer sends every packet twice.

- Realtime no longer sends every packet twice. The duplicate source copy on the second path
  filled the slower leg's send buffer and raised its delay floor; loss is covered by repair
  symbols alone, as at Bulk and Auto.
- A client starts once one path is up; missing paths keep redialling and join later (ADR-0089).
- Realtime now defaults to full delivery (rho = 1) like Bulk and Auto
  (ADR-0090). On a long outage it delays data instead of dropping it. Partial
  delivery (`window_reliable = false`) stays as an experimental setting and
  prints a startup warning: it has known stalls.
- The default congestion controller is now the in-tree `bbr_rs` with a sender
  hand-off gate (ADR-0086). In the scored session every row
  finished (120 of 120, against 1 that never finished on the old stack), the
  window collapse is gone, and Bulk in-order delay is far lower; CPU per GB is up
  by at most 9.5 %.
- Realtime starts faster: the start-up rate (T-send) is on by default.
- Two-path fail-over no longer stalls: when one path goes dark, placement moves
  traffic to the other at once (recovery 0-0.8 s on the VM, against 11-18 s
  before).
- A path that dies in one direction comes back faster: the accepting end closes
  it with close code DEAD and the client redials at once (ADR-0085 Amendment 3;
  return 0.2-0.3 s on the VM, against 1.9-3.1 s before).
- The turn size and packer hold now follow the delay dial instead of the preset
  name; presets behave as before.
- Wire protocol version 12: both peers prove a pre-shared key (`--psk-file`) in
  the handshake, and the session token and rejoin proof of version 11 (ADR-0085)
  stay. Peers on other versions are refused (ADR-0088).
- Peers are authenticated by default: without `psk_file` or `--insecure`, `run`,
  `perf` and `check` refuse to start.
- `--pin-cert` and the `pin_cert` setting are removed: the server's certificates
  are generated again at every engine start, so a pin could not survive a
  session replacement. The pre-shared key authenticates the server (ADR-0088).
- A key file that its group or others can read (unix), an all-zero key and the
  public `--insecure` key as a key file are refused.
- The loss estimate no longer counts a packet our own send buffer dropped as
  network loss on the second path, and it reads the eviction gauge as a level
  rather than the last tick.
- A repair's fate is judged over the symbols it actually covers.
- The loss feed counts only datagrams that left the host: a datagram quinn
  evicted locally is no longer network loss (a bug fix).
- Start-up log lines no longer read the protocol hint.
- The Copa queue target is `m_q = 1 + q(delta)` from the delay dial, with no
  per-hint table (hint-queue-target); the simulator shows no change at the presets.
- `raptorpath --version` prints the version, and `perf` reads `--config` like
  `run` (the file lies under the command line; the role comes from `--server` /
  `--client` only; the tunnel keys `tun_*`, `route`, `dns` and `status_addr` have no
  effect there, perf uses an in-memory TUN).

### Added

- A restarted client is served without restarting the server: a key holder's new
  session replaces the one the server held, and the client dials again while the
  server restarts its engine (ADR-0088).
- A path that goes dark is re-dialled every 2 s and rejoins the session with a
  session-bound proof (ADR-0085); outage runs now complete.

### Fixed

- A lost resend is judged by the same per-path rule as an original, so it is
  re-detected in 14-24 ms instead of 62-130 ms on the two-path test link.
- The sender emits at most one new symbol per gate grant.
- `bbr_rs` restarts its bandwidth sampler after the connection drained, no longer
  runs its start-up plateau test on probe-RTT rounds, and publishes its window in
  the right order.
- The repair taper cache refreshes by count and age at every retention setting.
- The in-flight count is honest.
- A dead peer is noticed faster: no end flush on a dead leg or a closed
  generation, so the client exits about 32 s after the peer dies (was 35 s).

### Removed

- About 50 experiment switches whose arms were accepted or dropped (for example
  `RWM_FATE_SPAN`, `RWM_TAPER_CADENCE`, `RWM_HOFF_QWIN_AFTER`,
  `RWM_BBRRS_IDLE_RESTART`, `RWM_BBRRS_PROBERTT_NOFULL`, `RWM_ACK_MERGE`,
  `RWM_WIRE_COMPACT`, `RWM_MTU_FLOOR`): each is now its accepted behaviour, always
  on (the untangle, ADR-0087).
- The remaining experiment switches are gone; the shipped behaviour is fixed (code at
  tags `pre-flags-gone`, `archive/bl-machine`, `archive/RWM_*`); store, burst and
  placement-temperature overrides exist only in test-seams builds.
- The legacy congestion-controller machine (quinn's BBR, NewReno and Cubic, and the
  sender without the hand-off gate): `bbr_rs` with the gate is the only machine, and a
  set `RWM_QUIC_CC` or `RWM_HOFF_GATE` is ignored (ADR-0091; code kept at tag
  `archive/bl-machine`).
- The Copa substrate option and its wire signals (kept at tag
  `archive/copa-substrate`), and the generation-coding stack (coded-only window,
  generation coding, systematic repair; lost to the plain window at 9 of 9 cells;
  kept at tag `archive/generation-seat`). The config keys `window_coded_only`,
  `window_generation_coding` and `window_systematic_repair` are startup errors
  that name the removal.
- The config keys `ge_burst_factor` and `realtime_burst_extra`: they were parsed
  and merged but never read. A config file that names them is refused, with the
  key in the message.
- Unused dependencies `pem`, `statrs`, `thiserror` and `tokio-test`; `sha2` moved
  to dev-dependencies (only the pin tests use it).

### Docs

- `examples/raptorpath.toml`: a documented two-path client config with a
  pre-shared key and the hint; a test parses it.

- README getting-started section, a known-limits page, and wire-version text
  corrected to 11.
- Licensed under MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`).
