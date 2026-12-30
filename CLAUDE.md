# Raptorpath — standing rules for agents

## THE NO-MODE-SWITCH INVARIANT (non-negotiable)

The architecture's central claim (paper §5.10, ADR-0064, ADR-0098) is ONE
machine parameterized by two prices, δ (bandwidth against latency) and λ
(delivery), and the order hold H, on measured anchors — continuous in
each, with NO mode bit. r, the give-up age and the delivered share are
results, never declared. This applies to the visualizer as much
as the engine. The user rejected the architectural mode-switches twice
(the decoder split; the hint-selected CC), and the visualizer reproduced
the same defect three times through well-meaning shortcuts (fixed-anchor
at a preset; a ρ-gated hint flip; a threshold-keyed hint boundary) — the
user caught and rejected every one of them in direct review. The pattern,
not the instances, is the enemy.

Concretely, in the engine, the visualizer and any model of the machine:

- NO `if (hint === ...)`, NO threshold on δ, λ or H (or on ρ, which
  survives only in the closed-form triangle explainer, never in a
  simulation) that selects a different code path, law, or
  constructor argument. If two behaviors must both
  exist, express them as ONE formula continuous in the dial (e.g. the
  shipped rate law: r(β) = (1−β)·r_anchor + β·r_late-is-fine, both terms
  always computed, β = bulkness_of_delta(δ)).
- λ is the delivery price — an INDEPENDENT dial beside δ (ADR-0098; λ = ∞
  never gives up and is the old ρ = 1). It must compose with δ everywhere;
  it never selects a machine. The retention dial ρ is gone from the engine
  (ADR-0098 change (b)) and from the L0 model's simulation (visualizer
  step 7, 268c313e), which takes the engine's give-up law from
  `raptorpath-core`; it survives only as an input of the closed-form
  triangle explainer (`raptorpath-math`, the page's explainer panel).
- A bit derived from a dial is the same mode bit renamed: `reliable =
  (λ = ∞)` (the old `ρ ≥ 1`), `realtime = (δ < x)` and the like are
  forbidden wherever they select a branch.
- The protocol hints (Bulk/Auto/Realtime) are NAMED POINTS on the dials,
  never modes.
- A behavior step across any preset point is a defect even if each side
  is individually correct.
- Existing branches on a hint or a dial (hint and δ in the engine and
  the L0 model; ρ only in the triangle explainer's closed forms in
  `raptorpath-math`) are recorded debt (law ledger, paper §11.3), never
  precedent. Do not copy the pattern; retire a
  site or bound it with a test.

Enforcement (do not weaken these; extend them when touching this area):
- `raptorpath-visualizer/test_visualizer.mjs` — law continuity+monotonicity
  through every preset (±2% nudges) and sim-behavior continuity across the
  Bulk preset.
- `raptorpath-visualizer/test_visualizer_ui.mjs` — ONE hint string at every
  dial position, each running the named point λ = ∞, with no ρ dial
  feeding the simulation (stub-DOM routing gate).
- `raptorpath-wasm` `test_continuum_one_law_across_the_dial`.
- `raptorpath-core` (ADR-0077; it holds the give-up law, `giveup`, which
  the engine re-exports and the L0 model calls at its resend site):
  builds for `wasm32-unknown-unknown` and passes its source deny-list test
  in `build_visualizer.sh`; every core function taking δ, λ or H carries the
  preset ±2 % continuity test (λ also at λ = ∞, the named point), every
  function taking N an absolute test at N = 1 and N = 2.

Both mjs gates run in `build_visualizer.sh`, which CI runs on every push;
a failure fails the build.

Engine enforcement: `raptorpath/tests/rho_deny_list.rs` (CI `gates` job)
fails on any comparison on ρ that selects a branch in engine code, and on
any occurrence of the retired retention bit (`window_reliable` and the
names derived from it) outside the removed-key tombstones that refuse an
old setting (ADR-0084 Amendment 1, ADR-0098). No exception is in use:
Amendment 3's `rho1-debt-exception` rows were retired with the ρ < 1 seat
(ADR-0098 change (b)). The tombstones are pinned with ceilings, so the
list can shrink and never grow. `raptorpath/tests/hint_deny_list.rs`
(CI `gates` job) pins every hint, δ and λ site in engine code by name,
shrink-only.

## Process rules (pointers; the detail lives where linked)

- **Read `docs/direction.md` before any speed or latency work.** It holds
  the order of work after 0.2 (seat map first, no mechanism before its seat
  is measured) and the stop rules that came out of the 0.1 -> 0.2 failures.

- **No engine merge on a Bulk-only guard.** Bulk rows send no repair
  slots, so they cannot see a change to the repair path. A guard for an
  engine change carries off-Bulk stages with execution witnesses (roadmap
  node `meas-guard-bulk-blind`).
- **One change per VM session** (owner, 2026-12-08; replaces the
  2026-12-02 batching rule). Plan rework, not VM time, is the bottleneck:
  a bundle turns each surprise into a full re-run. Each session tests one
  change against main and scores only what that change should move; the
  rest is reported. The change shows its own gauge acting and carries its
  registered prediction; the stages are its needs
  (`docs/derivations/guard-offbulk.md`). Use the shorter routes where they
  apply (gauge-only and identity variants, conditional stages, the sim
  truth check as a screen before VM time). Never shorten rows or cut n to
  save time: 4 s rows cannot show the collapse, and n = 3 reported a
  1.2 % loss that n = 6 did not reproduce.
- **Bug fixes are branches, not switches.** A fix
  that restores intended behaviour and adds no law term, constant or dial
  reading lands as a fix branch, always on: no env switch, no off path.
  Its bar: a test that fails without it, its gauge firing on the VM rows,
  and no regression against main. As the exception to one change per
  session, fix branches may be stacked into one combined branch and tested
  together: each fix still shows its own gauge, the tree that merges is
  the tree that was tested, and a regression is split by testing the
  single branches. Never stack a fix with a law or preset change. A switch
  is for an experiment still being designed or a test seam, and goes when
  the change is accepted or dropped.
- **Work runs in parallel by default.** Derivations, designs, simulator
  rounds and host-side checks never wait behind a VM session or the engine
  freeze; keep several workers going while the VM runs.
- **The release binary stays byte-identical** unless a change means to
  alter it. `.github/workflows/binid.yml` compares the binary, `.text` and
  `.rodata` on every push touching sim, clock, seam, account or manifest
  code. A deliberate change says so with a `binid: expected-change
  <reason>` commit line (ADR-0082).
- **The roadmap moves with the work.** Each result, merge or owner
  decision updates `docs/roadmap/nodes.yaml` in the same push, and
  `tools/roadmap/build.py` and `check.py` run before it.

## Testing discipline (the lesson behind the gates)

Ordinal tests ("A more than B") do not catch routing bugs — assert
ABSOLUTE law invariants at the anchor points, and assert that the wiring
between layers actually routes there (MEASUREMENT DISCIPLINE rule 1 in
`docs/measurement-discipline.md`: prove the mechanism under test executes).
Every documented model-vs-engine divergence must carry a test that BOUNDS
it, not prose that describes it.

## FORMULA-FIRST LAWS (from the store-cap review, ADR-0070, in git history at ac1aed1)

A law that is measured exhaustively but never READ as a formula is not
verified — it is only pinned. The store-cap law carried nine always-on
absolute pins, two component benches and an L1 gauge for a month while
being quadratic in the path count where its own doc comment described a
linear quantity, and one term of it had no provenance in the repository
at all. Every pin passed. They were all asserting that the code computes
the model; none asked whether the model was right.

- **No law ships without its formula and its derivation IN THE PAPER,
  before the code.** Each symbol gets a one-line provenance: measured
  (with the sweep), cited (with the reference), a declared dial, or a
  resource bound stated outside the law. "Argued in a commit message" is
  not provenance, and a constant with none does not ship.
- **Design review presents the FORMULA, not the diff.** Put the
  expression on a line by itself next to the sentence it is supposed to
  implement, and check that the sentence and the expression agree in
  SHAPE (order in N, units, monotonicity) before looking at any number.
- **Every clamp gets a bind-fraction gauge**, reported. A clamp that
  always binds turns its law into a constant and hides the law's shape
  from every measurement taken through it.
- **A law measured pinned or degenerate over its operating range is a
  DEFECT FINDING requiring a ledger verdict — never an explanatory
  footnote.** See MEASUREMENT DISCIPLINE 17 and 18 in
  `docs/measurement-discipline.md`.

### No unexplained constant, clamp or mode switch (owner, 2026-12-23)

Owner: "there are no clamps, mode switches or constants unless you can
explain where they come from."

- **Scope: everything that decides an outcome**, not only engine laws:
  scoring rules, rails, stop rules, screen bounds and test bounds too.
- **What is not provenance:** a number back-solved to hit an anchor or
  pass a screen; a number borrowed from another law because the units
  match; a "safety stop"; a value inherited from a library or a default
  nobody derived. Each is a constant without provenance.
- **A clamp's bound is a constant.** It needs provenance as well as its
  bind-fraction gauge.
- **An option that fails this rule is not an option.** Drop it before
  asking and say so in one line. If one form survives, build it and
  report it; do not offer a menu. Ask the owner only for a value only the
  owner can declare, and name that exact value.
- **Existing unexplained constants are recorded debt** (ledger
  UNDERIVED), never precedent. Retire them when their area is touched;
  do not copy them.

## Scope rules

- The visualizer (`raptorpath-visualizer/` + `raptorpath-wasm/`) is an L0
  model: never change engine *behaviour* for a visualizer feature
  (ADR-0077). Two things may cross the boundary, each in its own commit:
  (a) a closed-form law the model evaluates moves to `raptorpath-math` with
  its paper derivation (ADR-0076 phase 6); (b) a per-tick decision the
  model takes moves to `raptorpath-core`, I/O-free and wasm32-clean
  (`docs/derivations/shared-core-design.md`). An engine-side step is a
  zero-behaviour-change refactor, proven by the decision pins, the host ns
  bench and a §41c guard (plan id `g41c`, the shipped machine; waived only
  for an identical release-binary sha). A model-side step is a deliberate model change with a
  `GOLDEN_CAPTURE=1` re-capture. Code that moves from now on is class A
  only: no hint type, no dial-selected (δ, λ, H, ρ) or path-count-selected
  branch, no env read.
  Known debt already in `raptorpath-math`: `p_fec_normal`'s cut (W22)
  keeps a bounding test until it is fixed
  (`test_p_fec_normal_vs_paper_phi_divergence_is_bounded`, in `raptorpath-wasm`). `find_t_cut` (W14) has no
  bounding test and no reader since its call site went (`c42331e9`); it is
  deleted, not bounded (roadmap `model-delete-dead-laws`, ledger C13).
  A decision is shared only when the model holds all its inputs, with an
  "executes" witness. Simulation plumbing (link, RNG, stepping, hint
  selection) stays in `raptorpath-wasm`.
- The wasm sim's golden fingerprints pin the model era; re-capture them
  (`GOLDEN_CAPTURE=1`) only for a DELIBERATE model change, and say so.
