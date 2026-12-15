# ADR-0091: One congestion controller

## Status: Accepted (owner, 2026-12-15)

It supersedes only two lines of earlier ADRs: ADR-0086's consequence "the legacy override stays
(`RWM_QUIC_CC=bbr RWM_HOFF_GATE=0`) as the comparison arm", and ADR-0087's "an unknown `RWM_QUIC_CC` value is a
startup error". The rest of both stands.

## Context

ADR-0086 made `bbr_rs` with the hand-off gate the default and kept quinn's BBR without the gate (the BL machine) as
the comparison arm, selected by `RWM_QUIC_CC` and `RWM_HOFF_GATE=0`. `RWM_QUIC_CC` also still accepted `newreno` and
`cubic`. The BL machine is reported only and is never scored. Its last uses were the promotion lines (ADR-0086, the stack
session, the untangle identity's BL stage), and those are decided. Nothing at the default reads `hoff_gate = false`.
Keeping the legacy sender and the controller choice costs code in the sender, the owner and the harness, and every
test of the default machine has to say it is not the legacy one.

## Decision

- `bbr_rs` with the hand-off gate is the only machine. quinn's BBR, NewReno and Cubic are no longer selectable, and the
  legacy no-gate sender is gone.
- A set `RWM_QUIC_CC` or `RWM_HOFF_GATE` is ignored, as every removed gate is. There is no startup error. A harness row
  that still sets either one on a new binary voids on the machine witness (`tools/l1/machine_witness.py`).
- The controller echo no longer names the env variable. It keeps the substring `burst-robust BBR`, which the
  harness reads, and it never contains `quinn congestion controller: BBR`. The `[HOFF]` line keeps `gate=on`.
- The code is kept at tag `archive/bl-machine`, on the commit that also carries tag `pre-flags-gone`.
- Seat policy: a future registration that wants a quinn-BBR reference runs a pinned old-binary seat built from
  that tag, as BASE seats are built today. Its plans keep the `legacy` machine and the env pin. Sim tests that
  were calibrated on the legacy machine are removed; where a property was only witnessed there, it is asserted on the
  default machine.
- Wire types are untouched.

## Consequences

- The release binary changes (`binid: expected-change`). The default path is the same machine: the proof is the sim
  decision trace of the default before and after (the removed `[FSCC]` test-seam line aside).
- The comparison arm of ADR-0086 is gone. A comparison against quinn's BBR needs a seat built from the archive tag, and
  its numbers are measured on that tag's code, not on the shipped binary.
- `RWM_QUIC_CC` and `RWM_HOFF_GATE` stay in the harness scrub list (`tools/l1/scrub_env.txt`), because a BASE seat built
  before this change still reads them.
- Node `cc-vm-bbrrs-alone-guard` (a gate-off machine) has nothing left to measure on the shipped engine.
- The ρ < 1 intake bound and the spare-latch debt of ADR-0086 are unchanged: the gate is now unconditional, so the
  recorded Realtime goodput trade applies to every build.
