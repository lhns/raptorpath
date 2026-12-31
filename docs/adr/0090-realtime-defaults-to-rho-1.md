# ADR-0090: Realtime defaults to ρ = 1 for release 0.1

## Status: Accepted (owner decision 2026-12-14). Supersedes in part ADR-0084 decision 6 and Amendment 1 (Realtime's preset ρ, "declared 0.99" / EVICT). Superseded in part by ADR-0098 (2026-12-27, change (b)): ρ < 1 is no longer settable; `window_reliable` and `--window-reliable` are startup errors pointing to `delivery_price`. Every preset still retains until acknowledged (ρ = 1 = λ = ∞). Superseded at the Realtime point by ADR-0099 (proposed 2026-12-30): Realtime's λ = 124 gives up a resend that would arrive later than 3.5× its flow's mean delay; Auto and Bulk keep λ = ∞.

## Context

Until now the Realtime preset resolved `window_reliable = false` (ρ < 1, late data may be dropped), while Bulk and
Auto resolved ρ = 1. The site was a hint-keyed default in `config.rs` `resolve` (`window_reliable.unwrap_or(hint !=
Realtime)`, roadmap `rate-hint-rho-default`, ledger S09). ρ < 1 has known stalls: a lost packet can be neither
resent nor dropped and a lost final packet is never resolved (`rec-evict-blocker-unresolved`); peers with different
retention settings stall (`rec-mixed-rho-stall`). The release assessment (H4) found this unfit as a default.

## Decision

1. **Every preset names ρ = 1.** The default is `window_reliable = true` at Realtime, Bulk and Auto; the hint is no
   longer read to pick it. ρ stays an independent dial: `window_reliable = false` (ρ < 1) is accepted at any hint.
2. **ρ < 1 is experimental in 0.1.** Setting it prints one startup warning naming the known limits. The warning is
   the only reader of the value beyond the existing plumbing; no behaviour branches on it.
3. **No law, constant or wire change.** The ρ = 1 seat is the one Bulk and Auto already run. The Realtime δ anchor,
   rate law and symbol size are untouched.

## Consequences

- On a long outage Realtime delays data (backpressure at intake, retransmit until acked) instead of dropping it.
  Realtime in-order delay under loss can rise; the owner accepted this trade.
- The hint debt table loses its two ρ-default rows (`preset` exit; allowed-count ceiling 16 → 14). The ρ deny list
  does not grow.
- Realtime sim and VM rows that relied on the default being ρ < 1 now set `window_reliable = false` explicitly.
  Bulk and Auto rows are byte-identical.
- Guard: `docs/derivations/reg-rel-realtime-rho1.md`. A broken delay rail there is reported, not a block; the merge
  condition is no stall and every run completes.
