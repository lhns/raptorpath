# ADR-0087: Remove the Copa substrate option and the generation stack

## Status: Accepted (owner rulings 2026-12-09; code removed on the untangle stack, D2 and D1)

## Context

Both were selectable machines beside the shipped default, reached only by a switch or a CLI mode, and both kept
mode bits in the sender (paper §5.10, ADR-0064). The review `scratchpad/switches/gen-copa.md` (2026-12-09, read-only
on main `84330dcb`) set out what each is, what the default path still uses, and what deletion breaks.

- **Copa substrate.** `RWM_QUIC_CC=passthrough` (Copa owns the quinn window), the plain-mode delivery feed
  (`RWM_COPA_FEED`), the wire signal and compete mode (`RWM_COPA_WIRE`, `RWM_COPA_COMPETE`, ADR-0062), the δ
  override (`RWM_COPA_DELTA`) and the source pacing bucket (`RWM_CC_PACE`, `RWM_CC_PACE_HR`). Copa-sole measured
  0.57–0.97× BBR bulk on the clean substrate (roadmap `cc-copa-sole-substrate`); ADR-0068 Addendum 3 grows the
  hybrid out of `bbr_rs`, which the passthrough mode cannot host. Copa-sole is the hybrid's registered reference arm.
- **Generation stack.** Three CLI modes: `--window-generation-coding` (coded-only generation wire, measured bad twice,
  `cod-coded-only-wire`), `--window-coded-only` (refuted, `cod-fungible-window`) and `--window-systematic-repair`
  (the ADR-0056 arm, last measured good in July 2026). It ran `bbr_rs` without the hand-off gate and a 0.15 repair
  floor with no derivation (ledger F05, R09). The systematic-repair screen
  (`docs/derivations/systematic-repair-screen.md`, branch `systematic-test` `a063e182`) found main + flag WORSE than
  the default at 9 of 9 points (c1, c2, c8 × Bulk, Auto, Realtime; p = 0.002).

## Decision

- **Copa** (owner: "delete the switch, put copa into its own branch. we might wanna revisit it later for the bbr
  copa hybrid"): the substrate option goes, the Copa ESTIMATOR stays (`CopaState`, the app-echo cwnd law,
  `queue_target_mult`, `COPA_DELTA`, `hint_delta_price`). An unknown `RWM_QUIC_CC` value, `passthrough` included, is a
  startup error naming the accepted values. Code kept at tag and branch `archive/copa-substrate` (`c039d1ba`).
- **Generation** (owner: delete the bad modes, then, after the systematic-repair screen lost 9/9, delete systematic
  repair too): all three modes and their `RWM_GEN*`-family switches go; the CLI flags and TOML keys are startup
  errors naming the removal. `ControlMessage::GenerationDeficit` stays as a reserved wire variant; the generation
  codec stays as a `cfg(test)` oracle for the unified decoder. Code kept at tag `archive/generation-seat`.
- Both are owner rulings, not refutations by a battery on the current substrate for every arm (ADR-0073's routes do
  not cover the unrefuted systematic arm before its screen). Re-ask: Copa for the hybrid's S1 pacing seam or the
  Copa-sole reference re-measure; generation only as a systematic wire re-registered against the then-default, if
  the window machine misses a heterogeneous multipath target that block-aligned repair could meet.

## Consequences

- The sender loses `wire_mode`, `compete_on`, the feed arm, `cc_pace` and every `generation`/`coded_only`
  conjunct; `hoff_gate_on` is `gates.hoff_gate`, so the gate-off sender's only reader is the BL machine
  (`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`), which stays.
- Deny-lists shrink only: hint `ALLOWED_COUNT_MAX` 17 → 16 (the `wire_above_target` row); rho debt rows drop with
  the lines that held the bit.
- The Copa-sole bars of ADR-0068 Addendum 3 now need the archive revived onto then-main, or restating against the
  stored numbers (owner call; `cc-hybrid` is parked).
- `pipeline_depth_m_star` (math, wasm, visualizer) has no engine reader; its removal is a separate model commit.
- The sim's seeded `select!` poll order depends on the arm count. D2 removed the `CC_PACE` wake arm, so its host
  identity proof ran a variant with a never-armed placeholder in that slot (byte-identical to the parent); D1 keeps
  its two arms (the generation poll and the reserved deficit channel) disarmed, as U1 kept its dead request arm. The
  wait buckets of the removed arms stay in the `wait[..]`/`wake[..]` columns, always 0.
