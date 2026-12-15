# Changelog

## Unreleased (0.1)

First preview. Scope: the Linux tunnel and `perf` over up to two paths; see
[`docs/known-limits.md`](docs/known-limits.md).

### Changed

- Realtime now defaults to full delivery (rho = 1) like Bulk and Auto
  (ADR-0090). On a long outage it delays data instead of dropping it. Partial
  delivery (`window_reliable = false`) stays as an experimental setting and
  prints a startup warning: it has known stalls.
- The default congestion controller is now the in-tree `bbr_rs` with a sender
  hand-off gate (ADR-0086). The old quinn BBR stays available with
  `RWM_QUIC_CC=bbr` and `RWM_HOFF_GATE=0`. In the scored session every row
  finished (120 of 120, against 1 that never finished on the old stack), the
  window collapse is gone, and Bulk in-order delay is far lower; CPU per GB is up
  by at most 9.5 %.
- Realtime starts faster: the start-up rate (T-send) is on by default.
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
- Start-up log lines no longer read the protocol hint.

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

- Several experiment switches whose arms were accepted or dropped (for example
  `RWM_FATE_SPAN`, `RWM_TAPER_CADENCE`, `RWM_HOFF_QWIN_AFTER`,
  `RWM_BBRRS_IDLE_RESTART`, `RWM_BBRRS_PROBERTT_NOFULL`).

### Docs

- README getting-started section, a known-limits page, and wire-version text
  corrected to 11.
- Licensed under MIT OR Apache-2.0 (`LICENSE-MIT`, `LICENSE-APACHE`).
