# CLAUDE.md: proposed ρ wording after the ρ < 1 seat deletion (ADR-0098 change (b)), for owner approval

Draft only: CLAUDE.md is the owner's file and is NOT edited on branch `rho-seat-delete`. Every passage of CLAUDE.md that
mentions ρ (or the retention bit) is listed, in file order, quoted exactly (old) with its replacement (new). Line numbers
are CLAUDE.md on `rho-seat-delete` (= main). Why each changes: ADR-0098 decision 8 (b) and Consequences ("What ρ
becomes": ρ = 1 is λ = ∞; the (δ, ρ, r) triangle reads (δ, λ) plus H, with r, the give-up age and the delivered share
derived). The engine has no ρ after (b); the L0 model (`raptorpath-wasm`, the visualizer) still has its ρ give-up block
until its own λ re-capture (ADR-0098 Consequences, "The model"), so passages about the visualizer gates keep ρ where the
gate still exercises it.

CI note: `tools/ci/ledger_check.py` (gate 3d) checks that every path and test named in a CLAUDE.md enforcement paragraph
exists. The new wording names only `raptorpath/tests/rho_deny_list.rs`, `raptorpath/tests/hint_deny_list.rs` and the
existing visualizer/wasm tests, all present on the branch, so it passes as is.

---

## 1. The invariant's opening (lines 5-7)

Old:
> The architecture's central claim (paper §5.10, ADR-0064) is ONE
> machine parameterized by the (δ, ρ, r) triangle on measured anchors —
> continuous in δ, with NO mode bit.

New:
> The architecture's central claim (paper §5.10, ADR-0064, ADR-0098) is ONE
> machine parameterized by two prices, δ (bandwidth against latency) and λ
> (delivery), and the order hold H, on measured anchors — continuous in
> each, with NO mode bit. r, the give-up age and the delivered share are
> results, never declared.

## 2. The history sentence (line 11) — no change

> at a preset; a ρ-gated hint flip; a threshold-keyed hint boundary) — the

Kept: it records what happened in the visualizer, and that defect was ρ-gated.

## 3. The threshold rule (lines 17-18)

Old:
> - NO `if (hint === ...)`, NO threshold on δ or ρ that selects a different
>   code path, law, or constructor argument.

New:
> - NO `if (hint === ...)`, NO threshold on δ, λ or H (or on ρ, where the
>   L0 model still has it) that selects a different code path, law, or
>   constructor argument.

## 4. The independent dial (lines 22-23)

Old:
> - ρ is the retention contract — an INDEPENDENT dial of the triangle. It
>   must compose with δ everywhere; it never selects a machine.

New:
> - λ is the delivery price — an INDEPENDENT dial beside δ (ADR-0098; λ = ∞
>   never gives up and is the old ρ = 1). It must compose with δ everywhere;
>   it never selects a machine. The retention dial ρ is gone from the engine
>   (ADR-0098 change (b)); it survives only in the L0 model until that
>   model's λ re-capture.

## 5. The renamed bit (lines 24-26)

Old:
> - A bit derived from a dial is the same mode bit renamed: `reliable =
>   (ρ ≥ 1)`, `realtime = (δ < x)` and the like are forbidden wherever they
>   select a branch.

New:
> - A bit derived from a dial is the same mode bit renamed: `reliable =
>   (λ = ∞)` (the old `ρ ≥ 1`), `realtime = (δ < x)` and the like are
>   forbidden wherever they select a branch.

## 6. Recorded debt (lines 31-33)

Old:
> - Existing engine branches on a hint, δ or ρ are recorded debt (law
>   ledger, paper §11.3), never precedent.

New:
> - Existing branches on a hint or a dial (in the engine: hint, δ; in the
>   L0 model also ρ) are recorded debt (law ledger, paper §11.3), never
>   precedent.

## 7. The UI gate (lines 39-40) — no change

> - `raptorpath-visualizer/test_visualizer_ui.mjs` — ONE hint string at every
>   dial position including ρ < 1 (stub-DOM routing gate).

Kept: the gate still drives the L0 model's ρ dial, which (b) does not touch. It changes with the model's λ re-capture.

## 8. The core crate rule (lines 44-46)

Old:
> in `build_visualizer.sh`; every core function taking δ or ρ carries the
> preset ±2 % continuity test, every function taking N an absolute test at
> N = 1 and N = 2.

New:
> in `build_visualizer.sh`; every core function taking δ, λ or H carries the
> preset ±2 % continuity test (λ also at λ = ∞, the named point), every
> function taking N an absolute test at N = 1 and N = 2.

Note: "λ also at λ = ∞" is new content, not a rewording. It follows from λ = ∞ being every named point today, where a
±2 % nudge has no meaning (ADR-0098: no test on ∞). Drop the parenthesis if you want a pure rewording.

## 9. Engine enforcement (lines 51-57)

Old:
> Engine enforcement: `raptorpath/tests/rho_deny_list.rs` (CI `gates` job)
> fails on any comparison on ρ that selects a branch in engine code (ADR-0084
> Amendment 1). The only exceptions are Amendment 3's `rho1-debt-exception`
> rows, pinned by name; everything else is recorded debt with pinned
> ceilings, so the list can shrink and never grow. `raptorpath/tests/hint_deny_list.rs`
> (CI `gates` job) pins every hint and δ site in engine code by name,
> shrink-only.

New:
> Engine enforcement: `raptorpath/tests/rho_deny_list.rs` (CI `gates` job)
> fails on any comparison on ρ that selects a branch in engine code, and on
> any occurrence of the retired retention bit (`window_reliable` and the
> names derived from it) outside the removed-key tombstones that refuse an
> old setting (ADR-0084 Amendment 1, ADR-0098). No exception is in use:
> Amendment 3's `rho1-debt-exception` rows were retired with the ρ < 1 seat
> (ADR-0098 change (b)). The tombstones are pinned with ceilings, so the
> list can shrink and never grow. `raptorpath/tests/hint_deny_list.rs`
> (CI `gates` job) pins every hint, δ and λ site in engine code by name,
> shrink-only.

## 10. Scope rules, class A (line 173)

Old:
> only: no hint type, no δ/ρ- or path-count-selected branch, no env read.

New:
> only: no hint type, no dial-selected (δ, λ, H, ρ) or path-count-selected
> branch, no env read.
