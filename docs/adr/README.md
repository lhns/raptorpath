# Architecture Decision Records

One row per retained ADR. Numbers are stable: gaps are ADRs that were superseded
or that only narrated experiments. They were deleted in 94bf58d; git history
keeps them.
ADR-0071 moved to [`../research/successor-candidates.md`](../research/successor-candidates.md).

Conventions in the ADRs below:

- "Ledger" citations refer to the measurement ledger that `docs/status.md` and
  `docs/measurement-discipline.md` replaced (in git history; ledger at ac1aed1).
- `§` numbers refer to the current paper, `docs/fec-arq-model.md`.
- For what ships today, [`../status.md`](../status.md) is authoritative.

| # | title | status | summary |
|---|---|---|---|
| [0002](0002-packet-framing-after-decode.md) | Packet framing after FEC decode | Accepted | Length-prefix framing (`net/framing.rs`) recovers IP packet boundaries after decode. |
| [0003](0003-loss-estimation-is-broken.md) | Loss estimation is broken | Accepted | Loss comes from batch-sequence gaps and ACK echo, not from received-only counts. |
| [0004](0004-decoder-memory-leak.md) | Decoder map grows without bound | Accepted | Completed decoders are dropped at once; stale ones are evicted after `DECODER_TIMEOUT`. |
| [0005](0005-ack-mechanism-missing.md) | No ACK/feedback loop | Accepted | Receiver→sender ACK, result, report and ping/pong messages close the control loop. |
| [0007](0007-rtt-calculation-broken.md) | RTT depends on clock sync | Accepted | RTT is measured by echoing the sender's own timestamp. |
| [0010](0010-handshake-and-versioning.md) | Handshake and protocol versioning | Accepted | `RPTQ` magic + `PROTOCOL_VERSION` (now 8) on every message; a mismatch is refused at handshake. |
| [0011](0011-channel-backpressure.md) | Channels stall under load | Accepted | Larger bounded channels; TUN inject drops with `try_send` rather than blocking. |
| [0012](0012-platform-setup-ux.md) | Platform setup UX | Accepted | TOML config, profiles, preflight `check`, the `setup` subcommand. |
| [0013](0013-monitoring-and-observability.md) | Runtime monitoring | Accepted | `SharedStats` atomics, an axum `/status` endpoint and the `status` subcommand. |
| [0014](0014-duplicate-symbol-handling.md) | Duplicate symbol detection | Accepted | Decoders skip already-seen symbol ids. |
| [0015](0015-graceful-shutdown.md) | Graceful shutdown | Accepted | Ctrl+C flushes, notifies the peer with `Shutdown` and closes cleanly. |
| [0017](0017-mtu-aware-symbol-sizing.md) | MTU-aware symbol sizing | Accepted | Symbol size follows the smallest path `max_datagram_size`. |
| [0018](0018-connection-migration.md) | Runtime connection migration | Accepted | Paths are added and removed at runtime through `POST/DELETE /paths`. |
| [0020](0020-tls-cert-pinning.md) | TLS certificate pinning | Superseded by 0088 | Optional SHA-256 pinning of the server certificate (`--pin-cert`); removed, the peers prove a pre-shared key. |
| [0023](0023-gilbert-elliott-loss-model.md) | Gilbert-Elliott loss model | Accepted | A GE burst estimator feeds the rate controller; its burst multiplier was superseded by 0050. |
| [0031](0031-network-simulation-harness.md) | Network simulation harness | Accepted | Deterministic `SimChannel` + `MockClock` test harness in `tests/common`. |
| [0041](0041-simd-gf256.md) | SIMD GF(2^8) multiply-accumulate | Accepted | SSSE3/AVX2 split-table kernels behind the unchanged `gf256` API. |
| [0042](0042-bench-suite-consolidation.md) | Benchmark suite consolidation | Accepted | One `bench_suite.rs` replaces the ad-hoc benchmarks; see `benchmark-methodology.md`. |
| [0050](0050-fec-rate-control-redesign.md) | FEC rate control redesign | Accepted | BOCD loss quantile + spare-capacity budget replace the PI controller. |
| [0051](0051-canonical-evaluation-scenarios.md) | Canonical evaluation scenarios | Accepted | A scenario suite with explicit, falsifiable win conditions and a fidelity ladder (L0–L2). |
| [0052](0052-measurement-discipline.md) | L1 measurement discipline | Accepted | `measurement-discipline.md` is binding for every L1 verdict; refuted mechanisms retire in two stages. |
| [0054](0054-substrate-cc-policy-bbr-default.md) | Substrate CC is policy; BBR default | Accepted | `RWM_QUIC_CC` selects quinn's controller; BBR is the default and Cubic an opt-out. |
| [0055](0055-mtu-floor-1350.md) | MTU floor 1350 | Accepted | `min_mtu = initial_mtu = 1350` defeats quinn's PMTU black-hole false positive. |
| [0056](0056-systematic-wire-sparse-decoder.md) | Systematic wire + sparse-aware decoding | Accepted | Known sources never enter the matrix; decode cost scales with the deficit. |
| [0059](0059-per-path-recovery-clocks.md) | Per-path recovery clocks | Accepted | RFC 9002 loss detection generalized per path (`RWM_RECOV_MP`). |
| [0060](0060-sack-clocked-store-release.md) | SACK-clocked store release | Accepted | SACKed symbols free their store slot but keep their payload until the cumulative ACK. |
| [0061](0061-anchor-hygiene.md) | Anchor hygiene | Accepted | Anchors are measured-seed, discard clock gaps, and let floors expire. |
| [0062](0062-copa-wire-signal-competitive-mode.md) | Copa wire signal + competitive mode | Accepted | Copa-sole is the queue/tail arm of the CC surface; competitive mode is built but off. |
| [0063](0063-rstar-window-mass-provisioning.md) | r* window-mass provisioning | Accepted | r* provisions the window loss-mass quantile (`RWM_RSTAR_TAIL`); realized through the span machine. |
| [0064](0064-unified-span-machine.md) | Unified span machine + δ-honest shedding | Accepted | One decoder and one continuous span law across δ; shedding within the 1 − ρ budget. Superseded in part by ADR-0084 (the budget operand). |
| [0068](0068-copa-bbr-fusion.md) | Copa/BBR fusion | Proposed | One δ-priced controller over a measured rate model; targets measured, nothing built. Addendum 3 (direction accepted 2026-11-16, conditional on §48d): grow `bbr_rs` one formula at a time; needs a pacing seam. |
| [0069](0069-block-mode-disposition.md) | Block mode is legacy | Accepted, executed (`dacfd7c`) | The block/window fork was the last mode bit; after the Stage-3 re-test the window pipeline is the default for every hint and the block pipeline is deleted. |
| [0072](0072-one-store-law-at-every-path-count.md) | One store-cap law at every path count | Accepted | The `n_live < 2` guard is removed: the pooled δ-priced cap runs at N = 1; 1024 leaves the shipped seat. |
| [0073](0073-promote-or-archive-at-the-verdict.md) | An arm is promoted or archived at its verdict | Accepted | Supersedes ADR-0052's two-stage retirement: archive tag, §10 row with a re-ask clause, same-commit `RWM_FORWARD`/`[GATES]` update. |
| [0076](0076-workspace-restructure.md) | Workspace restructure | Proposed; questions decided 2026-11-12; phases 0–4 done | Phased: root README and dead lock, one EOL rule, ledgers out of archives, `docs/` and `tools/` to the workspace root, one derivations home (all done); fixtures copy (2b), source splits (5) and shared laws (6) open. |
| [0077](0077-shared-core-crate.md) | The model shares the engine's laws and decisions | Accepted | `raptorpath-math` for formulas, a new I/O-free `raptorpath-core` for decisions; engine moves are zero-behaviour-change (pins, ns bench, guard); class-A code only; amends CLAUDE.md's scope rule. |
| [0078](0078-one-symbol-framing.md) | One framing for every source symbol, sized by its sender | Accepted | `[u16 LE len][bytes]`* with zero padding as terminator at every hint; `WindowStart.packed` gone; wire v10 with the sender's symbol size in the handshake; an unframable symbol closes the tunnel. |
| [0079](0079-delete-taper-copy-branch.md) | Delete the taper copy branch | Accepted (owner 2026-11-19); engine change pending | Every proactive slot carries a coded symbol; retransmission is reactive only (NACK, stalled-hole refresh, tail sweep). ADR-0064's shed law stays at its NACK call site; the slot-time shed trigger is lost, and c8 in-order delay is unknown. Amendment 1 superseded in part by ADR-0084. |
| [0080](0080-ci-gate-and-flake-rule.md) | CI is the gate of record; a flaky test is a failing test | Proposed | Two-tier GitHub Actions on the public remote; a re-run pass fails unless quarantined; a timing test needs N consecutive passes. |
| [0081](0081-recovery-conservation-counters.md) | The sender accounts for every source seq | Proposed | S_sent = A + H + O_serv + O_strand plus stuck and execution witnesses, asserted by every loopback test; debug-only first, release on the next guard batch. Identity superseded in part by ADR-0084. |
| [0082](0082-deterministic-simulation-under-quinn.md) | Deterministic simulation under quinn | Proposed | One engine clock function over tokio's pausable clock; both peers in one process with an in-memory socket under quinn. |
| [0083](0083-model-check-the-recovery-protocol.md) | Model-check the hole lifecycle | Proposed | stateright model in a new `raptorpath-model` crate, hand-written first, then over core decisions once the clamp, sweep target and intake pause are extracted; Kani on CI. |
| [0084](0084-every-verdict-reaches-the-receiver.md) | Every verdict reaches the receiver | Accepted (owner 2026-11-20); engine change pending | Every abandoned seq gets a verdict and the receiver is told by a `WindowFloor` (wire v11); a store and the source-rate bound at every ρ (delay under overload); the 1 − ρ budget counts receiver abandonment; `window_rho`, Realtime declared 0.99. Amendment 1 (2026-11-20): the `window_reliable` flag leaves. Amendment 2 (2026-11-21): every verdict sends a last copy with the floor; acks merged by (next_expected, G_rx) pair. Amendment 3 (2026-11-21, Accepted): sender side first; the receiver's old arm at named sites, with a fallback that expires with the exception (Q-a accepted); the floor pass's H is derived first (Q-b answered (iii), H pending derivation). |
| [0085](0085-leg-rejoin-session-binding.md) | Leg rejoin: session binding, revival, close codes and session end | Accepted | A per-session 128-bit token sent once; later Handshakes carry an HMAC of it over the new connection's TLS exporter (constant-time compare, early data off, one pending rejoin per leg); a verified Handshake read is an arrival; deliberate closes (PATH_REMOVED, SESSION_END) end legs without a death; the client ends after T_end, its own declared QUIC idle timeout, with no arrival; every other loss or close is a death; the server keeps one session per process and stays up after SESSION_END. Wire change in its own bump, independent of the frozen ADR-0084: main's version + 1 at merge (v11 if it lands first; ADR-0084 then bumps again). |
| [0086](0086-bbr-rs-and-handoff-gate-default.md) | bbr_rs and the hand-off gate are the default | Accepted | `RWM_QUIC_CC` unset selects `bbr_rs` and `RWM_HOFF_GATE` unset is on, exactly the stack session's S arm; `=bbr` and `=0` stay as the legacy override. Merges only on the supplement pass (reg-bbr-stack-promotion.md §10 on `stack-session`). The Realtime goodput trade is recorded no-mode-switch debt. |
| [0087](0087-remove-copa-substrate-and-generation-stack.md) | Remove the Copa substrate option and the generation stack | Accepted | Owner rulings 2026-12-09: the Copa substrate option (passthrough, feed, wire signal, compete, CC_PACE) goes and the Copa estimator stays; all three generation modes and the RWM_GEN* switches go after systematic repair lost 9 of 9 screen cells. Unknown RWM_QUIC_CC values and the removed CLI flags and TOML keys are startup errors. Code kept at archive/copa-substrate (tag and branch) and archive/generation-seat. |
| [0088](0088-pre-shared-key-and-session-replacement.md) | A pre-shared key authenticates both peers; a key holder's new session replaces the old one | Proposed | ADR-0085's exporter HMAC keyed by a 32-byte PSK for a new session, both ways, client first; no key and no `--insecure` refuses to start; `--insecure` is a public key on the same path; a PSK proof while a session exists closes SUPERSEDED, the server engine restarts on the same ports and the client redials. Wire v12, same layout. |
| [0089](0089-start-with-a-missing-leg.md) | The session starts on the legs that are up; a missing leg joins later | Accepted | A leg is live only after its first verified Handshake read; an unjoined leg is attempted like a dead leg (a first attempt silent for T_a is released); one PSK opener per client, taken after the QUIC handshake; both ends start at min(all joined, first join + T_a), the client dialling in index order; no leg within T_end ends the client. No wire change, no new constant. |
| [0090](0090-realtime-defaults-to-rho-1.md) | Realtime defaults to ρ = 1 for release 0.1 | Accepted (owner 2026-12-14) | Every preset names ρ = 1; ρ < 1 stays settable (`window_reliable = false`) as an experimental setting with a startup warning. Realtime delays data on long outages instead of dropping it. Retires the hint-keyed ρ default (`rate-hint-rho-default`).
