//! The window sender's resolve-once policy: the derived constants that fix
//! `run_window_sender`'s behaviour for the lifetime of a tunnel.
//!
//! Every field of [`SenderPolicy`] is resolved once by
//! [`SenderPolicy::resolve`], in the `RuntimeGates::resolve()` shape
//! (`src/gates.rs`), and never reassigned. Every expression is pure — reads of
//! `gates` fields, the caller inputs, and each other. `RuntimeGates` remains
//! the sole env reader (nothing here calls `std::env`).
//!
//! The mechanism-liveness `info!` echoes stay in `run_window_sender`: they are
//! startup side effects, and hoisting them would reorder the log against the
//! `WindowStart` broadcast and the stall-witness spawn. For the same reason the
//! span-law trace's t0 (`span_diag_start_us = now_us()`) is not resolved here:
//! the sender rebinds `pol` with it at its point in setup.
//!
//! Not covered here — everything `run_window_sender` reassigns after setup:
//! the dynamic-cap cache (`dyn_store_cap`, `pa_*`), the per-path echo-ratio
//! state (`percap_k`), the DIAG counter set, and the two DIAG t0 stamps. The mutable emission
//! state lives in [`SenderState`](super::emit_source::SenderState).

use super::{MAX_WINDOW_SIZE, RELIABLE_STORE_MAX, shed_armed};
use crate::control::fec_rate::ProtocolHint;
use crate::gates::RuntimeGates;
use crate::scheduler::ANCHOR_MIN_SAMPLES;

/// Symbols that must be outstanding to buy one delivered-rate sample, at the
/// shipped merged-ack cadence.
///
/// `PathState::on_ack` calls `record_delivery` once per received ack datagram
/// and that call is the only site that pushes a `BwSample`, so "samples per
/// round" is "acks per round". The receiver
/// emits one control datagram per data message (`[CTLD]` ≈ 1.0), so this
/// factor is 1.
///
/// Written as a named factor because it is the term that would move if the
/// ack cadence changed (a stretch-ack scheme acking every m-th symbol makes it
/// m).
pub const MERGED_ACK_SYMBOLS_PER_SAMPLE: usize = 1;

/// RFC 6928 — "Increasing TCP's Initial Window" — raises the permitted initial
/// window to 10 segments. Cited, not fitted: the standardised size of the
/// first flight a transport may put on an unmeasured path.
pub const RFC6928_INITIAL_WINDOW: usize = 10;

/// The bootstrap floor of the store-cap chain, derived from its job (paper
/// §6.1).
///
/// The floor's job is that a transiently-tiny BDP estimate must not strangle
/// the pipe. That is two independent lower bounds on the same quantity:
///
/// 1. **Keep the estimators warm.** The BtlBw anchor every pooled cap law
///    consumes does not exist until [`ANCHOR_MIN_SAMPLES`] delivered-rate
///    samples are in its window (`PathState::bdp_anchor` /
///    `effective_btlbw` both return `None` below it). A floor that funds fewer
///    symbols than that per round cannot buy the samples that let the law take
///    over — the floor would be self-sustaining. At the merged-ack cadence
///    that is `ANCHOR_MIN_SAMPLES · MERGED_ACK_SYMBOLS_PER_SAMPLE` = 8 · 1 = 8.
/// 2. **Never open below the standard initial burst.** [`RFC6928_INITIAL_WINDOW`]
///    = 10.
///
/// ```text
///   STORE_CAP_FLOOR = max( ANCHOR_MIN_SAMPLES · MERGED_ACK_SYMBOLS_PER_SAMPLE,
///                          RFC6928_INITIAL_WINDOW )
///                   = max( 8 · 1, 10 ) = 10
/// ```
///
/// `max`, not `+`: the two clauses are independent lower bounds on one
/// quantity, so their conjunction is the larger of them.
///
/// The floor only binds where the chain's unclamped ask is under it (on the
/// shipped chain, `Σ(max_bw·min_rtt)` under 16 symbols at N = 2), so in
/// practice it moves only the degenerate end (loopback). Bounded by
/// `derived_floor_is_the_max_of_its_two_clauses_and_only_moves_the_degenerate_end`.
pub const STORE_CAP_FLOOR: usize = {
    let warm = ANCHOR_MIN_SAMPLES * MERGED_ACK_SYMBOLS_PER_SAMPLE;
    if warm > RFC6928_INITIAL_WINDOW { warm } else { RFC6928_INITIAL_WINDOW }
};

/// The bootstrap cap, derived from its job — and equal to the floor (paper
/// §6.2).
///
/// Derived, not shipped: [`STORE_BOOT_CAP`] is 128. This constant
/// stands beside the shipped value so the gap is a fact in the source, and so
/// an arm that tests it has a named quantity to set.
///
/// Boot's job: cap outstanding before the BtlBw anchor warms, tight so the
/// startup burst cannot pre-bloat the queue and inflate the min-RTT floor
/// (which would inflate the anchor itself). As requirements:
///
/// 1. **It must buy the samples that end it**: at least
///    `ANCHOR_MIN_SAMPLES · MERGED_ACK_SYMBOLS_PER_SAMPLE` = 8 symbols, or it
///    cannot warm the anchor in one round trip.
/// 2. **It must not open below the standard initial burst**:
///    [`RFC6928_INITIAL_WINDOW`] = 10 — RFC 6928 sizes the first flight on an
///    unmeasured path, which is exactly the state before the anchor warms.
/// 3. **Tight, otherwise**: select the smallest value satisfying 1 and 2.
///
/// ```text
///   STORE_BOOT_DERIVED = max( ANCHOR_MIN_SAMPLES · MERGED_ACK_SYMBOLS_PER_SAMPLE,
///                             RFC6928_INITIAL_WINDOW )
///                      = max( 8 · 1, 10 ) = 10   ≡ STORE_CAP_FLOOR
/// ```
///
/// Boot and the floor are the same quantity — the outstanding bound when the
/// law has no measurement to offer — so this is a `const` equal to
/// [`STORE_CAP_FLOOR`] rather than a re-statement of it. 128 is a fit to one
/// cell's link budget (≈1.5 × a 100 Mbit / 10 ms BDP), never swept.
///
/// It did not ship because boot also bound mid-transfer when `active_paths()`
/// emptied and the pooled chain fell through to the boot branch; replacing
/// 128 with 10 there would have deepened that cliff. The store-cap Σ now
/// ranges over the channel's membership (`net::channel_paths`), so boot is
/// reachable only at genuine cold start, where the two values are
/// indistinguishable — not yet re-measured, so it still does not ship. Bounded by
/// `store_cap_bench.rs::derived_boot_is_the_floors_twin_and_is_inert_only_once_the_cliff_is_closed`.
pub const STORE_BOOT_DERIVED: usize = STORE_CAP_FLOOR;

/// The outstanding cap before the BtlBw anchor warms (a few RTTs); the
/// shipped value (status §1), a fit to one cell's link budget, never swept.
/// See [`STORE_BOOT_DERIVED`] for the derived value.
pub const STORE_BOOT_CAP: usize = 128;

/// Everything `run_window_sender` decides once and then only reads.
///
/// Grouped as the sender itself is: the caller's pipeline selection, the
/// retention / flow-control laws, the unified span/shed laws, the recovery
/// plane, emission batching, and the instruments. Each value's rationale is
/// on its expression inside [`SenderPolicy::resolve`].
#[derive(Debug, Clone)]
pub(crate) struct SenderPolicy {
    // ── The caller's pipeline selection ──────────────────────────────────
    /// The (δ, ρ, r) named point the tunnel was opened at.
    pub protocol_hint: ProtocolHint,
    /// Retain-until-acked retention at the ARQ layer (ρ = 1).
    pub reliable: bool,

    // ── Retention / flow control ─────────────────────────────────────────
    /// Coding-window / retention width (the plain window's `MAX_WINDOW_SIZE`).
    pub win_cap: usize,
    /// Backpressure ceiling for the retention store (`RWM_STORE`).
    pub store_max: usize,
    /// The plain-reliable delay-based dynamic window cap is active.
    pub plain_dyn_cap: bool,
    /// Floor so a transiently-tiny BDP estimate cannot strangle the pipe.
    pub store_cap_floor: usize,
    /// `RWM_STORE_PATH_POOL`: per-live-path pool knee.
    pub store_path_pool: usize,
    /// The δ dial's deadline budget b(δ) at this tunnel's named point
    /// (`net::delta_budget_b`) — a number on a dial, resolved once. The laws
    /// that read it are continuous and monotone in it.
    pub delta_b: f64,
    /// SACK-clocked store release (ADR-0060).
    pub store_sack_release_on: bool,

    /// `diag_on && plain_dyn_cap` — under `RWM_DIAG` the per-path store
    /// attribution maps behind `[DIAG] sout=` are maintained. A gauge only.
    pub percap_track: bool,

    // ── The shed law (paper §5.6; ADR-0064) ──────────────────────────────
    /// δ-honest shedding, EVICT path only.
    pub shed_on: bool,

    // ── The recovery plane ───────────────────────────────────────────────
    /// Multipath recovery suppression: the per-flight hole law (reliable
    /// plain-window mode).
    pub recov_mp: bool,

    // ── Emission ─────────────────────────────────────────────────────────
    /// `RWM_EMIT_BATCH` as configured; live at every path count (Law 0,
    /// `net::emit_burst`).
    pub emit_batch_on: bool,
    /// `RWM_EMIT_BATCH` as configured, with no ρ or coding conjunct: the taper-cache refresh
    /// follows the burst bound and the 50 ms age whenever the gate is on (`emit_burst::taper_recompute_for`).
    pub emit_batch_gate: bool,
    /// The turn's first-send quantum: `RWM_EMIT_BURST` (64) at the Auto end of
    /// the dial, 1 at the Realtime end (`emit_burst::turn_quantum`).
    pub emit_burst: usize,
    /// The packer's hold, µs (`emit_burst::pack_hold_us`): 0 at Auto, 1 ms at Realtime.
    pub pack_hold_us: u64,

    // ── Instruments ──────────────────────────────────────────────────────
    /// `RWM_DIAG` master gate.
    pub diag_on: bool,
    /// `RWM_HOFF_GATE` (paper §6.8, on by default, ADR-0086): the sender hand-off gate.
    /// Not a dial.
    pub hoff_gate_on: bool,
    /// `RWM_HOFF_TIMER_WANTED` (paper §6.8, variant F1): the owner's republish timer
    /// only while the gate's last look was closed. Inert without `hoff_gate_on`.
    pub hoff_timer_wanted: bool,
    /// `RWM_ACKDIAG` master gate — the ack-cadence gauge (`net/ackdiag.rs`).
    /// Independent of `diag_on`: it prints its own `[ACKDIAG]` line on its own
    /// ~2 s cadence.
    pub ackdiag_on: bool,
    /// `RWM_WALLDIAG` master gate — the dead-wall onset/duration instrument
    /// (`net/walldiag.rs`). Independent of `diag_on` for the same reason
    /// `ackdiag_on` is: it prints ONE `[WALL]` line, at teardown.
    pub walldiag_on: bool,
    /// The span-law trace's t0. Not resolved by [`SenderPolicy::resolve`] (a
    /// wall-clock read, not a policy): the sender rebinds `pol` with it at its
    /// point in setup.
    pub span_diag_start_us: u64,
}

impl SenderPolicy {
    /// Resolve the sender's whole derived policy once, from the engine's
    /// `RuntimeGates` and the caller's pipeline selection.
    ///
    /// `gates` keeps its name so each expression reads as a plain gate
    /// lookup.
    pub fn resolve(
        gates: &RuntimeGates,
        protocol_hint: ProtocolHint,
        reliable: bool,
    ) -> Self {
        // Retention width: the plain window's coding window (paper §4.8).
        let win_cap: usize = MAX_WINDOW_SIZE;
        // Plain-reliable memory ceiling for the retention store. `RWM_STORE`
        // forces a static window (disables the dynamic BDP cap below); by
        // default the large retention ceiling stays and the delay-based
        // `plain_dyn_cap` bounds the outstanding window instead.
        let store_max: usize = gates.store_override.unwrap_or(RELIABLE_STORE_MAX);
        // Delay-based send-window cap for the plain-reliable path (paper §6).
        // A fixed RELIABLE_STORE_MAX (1024) is many BDPs at a 10 ms path, so the
        // unacked store builds a standing queue. Under loss every hole must
        // traverse that queue to recover, the cumulative ack (and the ack-clocked
        // pacing) freezes for a bufferbloat RTT, and single-path throughput
        // collapses. Bounding the outstanding window to a BDP-scaled cap keeps
        // the queue — and recovery latency — near one RTT. BtlBw×RTprop is
        // bufferbloat-robust (windowed-max rate × min-RTT floor). Active only
        // for the plain-reliable path and only when `RWM_STORE` is not forcing
        // a static window.
        let plain_dyn_cap = reliable && !gates.store_env_set;
        // Window = gain × BDP, gain = 2.0 (paper §6.2: unprovenanced as a
        // derivation). Its published analogues:
        //  - RFC 6182 §5.3 recommends 2*BDP buffers: "One BDP allows
        //    supporting reordering of segments by the network. The other BDP
        //    allows the connection to continue during fast retransmit";
        //  - BBR's cwnd_gain = 2 "bounds in-flight data to a small multiple of
        //    the BDP, in order to handle common network and receiver
        //    pathologies, such as delayed, stretched, or aggregated ACKs"
        //    (draft-cardwell-iccrg-bbr-00 §4.2.3.2; draft-ietf-ccwg-bbr §2.5
        //    re-derives the same 2 as "the minimum gain value that allows the
        //    sending rate to double each round"). BBR handles recovery by
        //    packet conservation and prior_cwnd, never via cwnd_gain.
        // This is `STORE_GAIN`. The boot cap before the BtlBw anchor warms
        // (`STORE_BOOT_CAP`) is tight so the startup burst can't pre-bloat the
        // queue and inflate the min-RTT floor (which would then inflate the
        // anchor itself); the anchor takes over once samples land. See
        // `STORE_BOOT_DERIVED` for the derived value.
        // Floor so a transiently-tiny BDP estimate can't strangle the pipe;
        // derived — see `STORE_CAP_FLOOR`.
        let store_cap_floor: usize = STORE_CAP_FLOOR;
        // Path-scaled outstanding pool (paper §6.1). A per-transfer outstanding ceiling (RELIABLE_STORE_MAX) leaves a
        // multipath sender store-starved: the pool must fund Σ per-path
        // (BDP + one recovery round), which grows with the path count. At every
        // N = live_paths ≥ 1 the dynamic-cap value is a sum over paths and its
        // ceiling is N × 2048 (`RWM_STORE_PATH_POOL`, the measured per-live-path
        // knee); there is no path-count branch (ADR-0072). The
        // `clamp(gain·Σ, floor, store_max)` control is the pure
        // `pooled_store_cap`'s off face, not an engine arm.
        let store_path_pool: usize = gates.store_path_pool;
        // The store-cap path set is not a dial: the dyn-cap phase's Σ-anchor
        // base and honest per-path cap sum range over the channel's
        // membership (`net::channel_paths`), the set `n_live` is counted from.
        // The `×N` deletion (paper §6.1). The pooled law's count multiplier is
        // removed from the value and kept in the ceiling:
        //
        //   cap = clamp( gain · Σᵢ(max_bwᵢ·min_rttᵢ), floor, N·knee )
        //
        // The quantity the pool must fund, Σ per-path (BDP + one recovery round
        // of runway) = `Σᵢ(gain·anchorᵢ) = gain·Σ`, is already linear in the
        // path count because the Σ is. One expression at every N ≥ 1 (ADR-0072).
        // The δ-priced value multiplier (paper §6.1) is the CoDel-derived
        // setpoint band instead of `gain = 2.0`:
        //
        //   cap = clamp( (1 + q(δ)) · Σᵢ(bwᵢ·RTpropᵢ), floor, N·knee )
        //   q(δ) = 0.05 + 0.05·(clamp(b(δ), ½, 2) − ½)/(2 − ½)  ==  (b+1)/30
        //
        // RFC 8289 §3.2 derives 5–10 % of RTT from Kleinrock power
        // maximisation. Two axes of one law, both scoped to `plain_dyn_cap`.
        // b(δ) at this tunnel's named point on the dial, once.
        let delta_b = crate::net::delta_budget_b(protocol_hint);
        // SACK-clocked store release (paper §6.3, ADR-0060). Releasing slots only on the cumulative frontier
        // makes SACKed-but-not-cumulative symbols hold slots a full frontier
        // round, so the store recycles at frontier latency, not path rate. Under
        // this law a SACKed seq is uncounted from the flow-control outstanding
        // (the window opens) while sent_store + retransmit_buffer + nack_retx_at
        // + source_path_map are kept until the cumulative frontier passes it —
        // release a store slot, never recoverability (see `sack_release_mark`).
        let store_sack_release_on = reliable;
        // The A* rate anchor (ADR-0061): An EWMA of the report-tick send rate (`est.
        // throughput()`) pins A* = 1 for the first seconds of a stream and is
        // flood-poisonable off a post-stall release burst. The repair: a
        // windowed-max send-rate anchor (`SendRateAnchor`) fed by the sender's
        // own send events — live within ~1 RTT, with gap-spanning/flood buckets
        // discarded.
        // δ-honest overload shedding (paper §5.6, ADR-0064): armed only on the
        // EVICT path (`!reliable` — the ρ = 1 retain contract is excluded by
        // construction). A hole whose retransmit can no longer meet the δ
        // deadline D = b(δ)·RTprop is dropped from the ARQ set instead of
        // serializing the stream behind it — but only while cumulative shed stays
        // within the derived 1−ρ budget (`residual_loss_after_fec`: ε̂·(1−P_fec)
        // at the live (r, A*, σ²) operating point). Budget spent ⇒ serialize
        // (ρ wins over δ).
        let shed_on = shed_armed(reliable);
        // The dial's position between the Auto and Realtime named points (paper
        // §6.8, "The turn from the dial"): the turn quantum, the packer's hold and
        // the brake's weights read it; no hint is read.
        let dial_phi = super::emit_burst::dial_phi(delta_b);
        // `RWM_DIAG` master gate. Carried into the emission step as
        // `SenderPolicy::diag_on` (the GLIFE fill tracking).
        let diag_on = gates.diag;
        // Per-path store-attribution gauge (no behaviour): under `RWM_DIAG` the
        // account maps are maintained so the DIAG `sout=` field shows each
        // path's share of the pooled outstanding (which path is holding the
        // unacked-frontier span). The maps feed the DIAG print alone.
        let percap_track = diag_on && plain_dyn_cap;
        // Multipath recovery suppression (paper §7.1, ADR-0059): the
        // per-flight hole law. Reliable mode only.
        let recov_mp = reliable;
        // Emission batching (`RWM_EMIT_BATCH`, default ON since the status §8
        // re-run scored FLIP-RECOMMENDED; `=0` is the per-symbol control arm,
        // echoed as `emission batching OFF`). The sender-emission
        // service wall is per-symbol loop cost: taper/span control math
        // (compute_repair_rate + predictive_loss_upper + exp/log, recomputed per
        // symbol), plus a full select! iteration (tail-deadline scan, SACK
        // drain, pacing refresh) and the waker churn of one-datagram-per-wakeup
        // handoff to quinn (syscall density is not the wall — quinn-udp GSO
        // already batches). Under the gate the sender:
        //   1. drains TUN intake in pacer-quantum bursts (≤ emit_burst symbols
        //      per loop iteration, ~64 KB — inside the flow-control store
        //      headroom, checked per symbol), so
        //      loop-iteration overhead amortizes and quinn's endpoint driver
        //      sees a multi-datagram queue;
        //   2. refreshes the derived taper/span math once per burst instead of
        //      per symbol (the A* send-rate anchor is still fed per symbol).
        // Window-reliable mode only. Every path count (Law 0, `net::emit_burst`): the burst
        // bound is emit_burst whatever the live set. The old single-live-path
        // scope (`c639d56`) was for the wire-v8 global-batch_seq striping-gap
        // misread, gone in v9 (per-path `path_seq`; `net::tests::t2_*`). The quantum
        // follows the dial (`turn_quantum`: 64 at Auto, 1 at Realtime), so no
        // hint selects the scope; `reliable` stays (the ρ-keyed debt of status
        // §3.3: batching steps off at ρ < 1). The taper
        // cache carries a 50 ms staleness bound (`TAPER_CACHE_MAX_AGE_US`, an
        // open constant, paper §11.2) so a low-rate bulk-hint tunnel never runs
        // the span/shed law on second-old anchors.
        let emit_batch_on = gates.emit_batch && reliable;
        let emit_burst: usize = super::emit_burst::turn_quantum(gates.emit_burst, dial_phi);
        let pack_hold_us = super::emit_burst::pack_hold_us(dial_phi);

        Self {
            protocol_hint,
            reliable,
            win_cap,
            store_max,
            plain_dyn_cap,
            store_cap_floor,
            store_path_pool,
            delta_b,
            store_sack_release_on,
            percap_track,
            shed_on,
            recov_mp,
            emit_batch_on,
            emit_batch_gate: gates.emit_batch,
            emit_burst,
            pack_hold_us,
            diag_on,
            hoff_gate_on: gates.hoff_gate,
            hoff_timer_wanted: gates.hoff_timer_wanted,
            ackdiag_on: gates.ackdiag,
            walldiag_on: gates.walldiag,
            // Sampled by the sender at its original point in setup (see the
            // module doc); rebound there via a struct-update on `pol`.
            span_diag_start_us: 0,
        }
    }
}

