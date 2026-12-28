# The L0 model on (δ, λ, H): scope of the model update (2026-12-28)

Read-only scoping. Nothing was built, run or changed. Every "unchanged" or
"changes" about a golden below is a **prediction**, with the command that
checks it (§4). Line numbers are main 1a70d4aa. For engine and paper files
they are `github/rho-seat-delete` (0555c6da + merges), which leaves
raptorpath-wasm, raptorpath-visualizer, raptorpath-math and raptorpath-core
untouched.

**Two departures from ADR-0098's "The model" sentence:**
- **There is no `resend_worth`.** The engine has `mu_of`,
  `give_up_ratio`, `Term`, `resend_margin`, `give_up`, `lambda_star`,
  `FlowDelay` and `Verdicts`. §1 says which of them cross.
- **The re-capture.** The conversion at λ = ∞ predicts the six main
  goldens unchanged. Only `test_knobs_golden` re-captures, because its rows
  are built at T = 0.4 and the conversion replaces L2 and `protected`, the
  T laws those rows exercise. The main `realtime` rows re-capture with (c)
  if they move.

Sources:
- CLAUDE.md (scope rules, gates);
- ADR-0098 (decisions 1–8, "The model") and ADR-0097 ("The model");
- paper §3.8.1 and §3.9 (on the branch);
- lambda-prereqs.md §4 and §7, and
  claude-md-rho-wording.md;
- docs/derivations/visualizer-three-knobs-plan.md §3.2, §3.3, Q-V2, Q-V4
  and Q-V5;
- docs/derivations/shared-core-design.md §4;
- roadmap nodes model-viz-three-knobs, meas-triangle-proof,
  model-three-knobs, model-law-delivery-price and
  model-user-realtime-lambda.

## 0. What the model holds today

- **Two pages from one wasm.**
  - `interactive-visualizer.html` (main's page) has the δ dial, the ρ dial
    `sl-rhoc` (→ `custom_rho`), the §4.10 triangle panel (`solve_*_rho`
    from raptorpath-math) and no H. Its gates are `test_visualizer.mjs` and
    `test_visualizer_ui.mjs`, the ones CLAUDE.md names.
  - `knobs-visualizer.html` (4cd376a6, on main; its title still says
    PROPOSAL) has T, δ, H, workload and outage, with ρ only as a readout.
    It has six named points, two of them at a finite T (Realtime call
    0.4 s, Buffered video 2 s). Its gates are `test_knobs.mjs` and
    `test_knobs_ui.mjs`. The plan (§3.2) says it replaces main's page on
    acceptance.
- **ρ in `raptorpath-wasm/src/lib.rs`:**
  - the give-up block at :2553–2585 (age > D(δ) ∧ budget min(1 − ρ, R),
    ledger M04);
  - `custom_rho.unwrap_or(1.0).clamp(0.9, 1.0)` at :2080, a clamp with no
    provenance;
  - `giveup_budget`, `shed_budget_residual`, `get_giveup_*` and `get_rho`;
  - about 15 tests that drive ρ < 1 (:3449–4790).
- **T in the model:**
  - the resend candidate test is L2 `knobs::resend_admissible(T, age, ô)`
    (:2378–2383);
  - the floor `update_floor` (:984) passes s while `seq_protected` is false
    (`knobs::protected`), and `commit_below_floor` resolves what it passed;
  - L1 `intake_expired`, `dequeue_expired` and the L3 readout
    `within_lifetime` act at the intake and the dequeue;
  - the five rows of `test_knobs_golden` (`knob_sim_tests.rs:569`) are all
    built at T = 0.4, and `tests/knob_vectors.txt` comes from
    `gen_knob_vectors.py`.
- **H in the model:** `consumer.rs` runs `release_at(t_det, H, t_floor,
  H_f)` on one stream, with `FLOOR_HOLD_S = 0` (Q-V5). It is output only,
  so no sender counter reads it.
- **Hint aliases:** `lib.rs:2065` maps the hint to δ only (bulk 0.005,
  realtime 50, else 0.5). H and λ come only from constructor arguments.
- **raptorpath-core** is empty. Neither the engine nor the wasm crate
  depends on it.

## 1. What crosses, and where

### 1a. To raptorpath-math (closed forms whose derivation is already in paper §3.9)

| function | form | paper §3.9 |
|---|---|---|
| `mu_of(λ)` | μ = 1/(1 + λ); 0 at λ = ∞ by IEEE | symbol table |
| `give_up_ratio(δ, λ)` | m_λ = 1 + (1 + λ)/δ | "The per-packet marginal" |
| `lambda_star_of(δ, a, b)` (scalar, split out of `lambda_star`) | λ* = δ·b/a − 1; NaN at a = 0 | "The λ at which a seq would be given up" |

The H release law does not cross. The engine's `FlowOrder` is stateful, per
flow, and built on `Instant` and `Bytes`. The model holds one stream, so it
lacks the per-flow input that CLAUDE.md requires before a decision is
shared. It is bounded instead (§1d).

The named-point table does not cross either. CLAUDE.md lets only a
closed-form law or a per-tick decision cross, and ADR-0097 decision 3 makes
`named_point` the one hint table. The model's copy is held to it by a test
(§1e).

### 1b. To raptorpath-core (per-tick decisions, class A)

`core::giveup` gets:
- `Term`, `resend_margin`, `give_up`;
- `lambda_star(δ, terms)`, which sums A and B and calls math's scalar;
- `FlowShare` and `FlowDelay` (the cumulative first-copy anchor d̄_f; times
  in µs are arguments);
- `Verdicts`, the verdict set V and F_w = min{s ≥ A_rx : s ∉ V}, with
  `insert`, `on_ack`, `floor`, `advance`, `repeat` and `floor_owed`.

Class A, read line by line:
- `Verdicts` (branch :183–262) is a `BTreeSet` plus two u64s, with no time,
  no dial and no hint;
- `FlowDelay` (:71–128) takes time as arguments, and its `Option<u64>` is
  "path unmeasured", not a dial;
- `give_up`'s `< 0.0` compares a sum affine in δ·μ. That is the `law` row
  `hint_deny_list.rs:111`, a δ-priced level and not a mode bit;
- none of them has an env read, a clock read or a path-count branch.

These stay in the engine:
- `SeqShares` (engine bookkeeping);
- `GiveUpGauge` and `GiveUpCurve`, which build the `[GIVEUP]` and
  `[GIVEUP-L]` strings;
- `one_way_us`. Its u64 `saturating_sub` is a clamp at 0 that the model's
  f64 `knobs::one_way_fwd` does not have. Both compute §3.9's ô = SRTT −
  RTprop/2. This gets a paper §11.3 row, not a crossing.

**The tests move with the code.** Mapped to CLAUDE.md's core rule:

| function | existing test (giveup.rs, branch) | requirement |
|---|---|---|
| `give_up`, `resend_margin` | `continuous_through_presets_in_delta_and_mu` | preset ±2 % in δ and in μ |
| `give_up` | `lambda_inf_never_gives_up` | λ = ∞, the named point, where a ±2 % nudge is vacuous |
| `give_up` | `one_flow_gives_up_exactly_past_m_dbar`, `multi_flow_sum_weights_by_k_over_n` | absolute at 1 and 2 terms |
| `give_up` | `undefined_inputs_resend`, `monotone_in_lambda_and_delta`, `band_edges_at_realtime` | NaN resends, shape, C14 edges |
| `lambda_star` | `lambda_star_is_the_flip_point` | exact flip |
| `FlowDelay`, `Verdicts` | `flow_delay_anchor_and_terms`, `floor_is_the_first_seq_not_given_up` | absolute |

None of these functions takes the path count. N enters only through the
resend path's ô, so the N = 1 and N = 2 absolutes live in the model sim
(§3).

**hint_deny_list, one form.** The scanner (`cmp_findings`, branch :124–150)
flags a δ identifier only inside a comparison operand, a `match` head or
`.min/.max/.clamp`. A δ passed as a call argument inside `if give_up(..)`
has no comparison token, so it is not counted. That blind spot is the one
the file's header already admits ("nor a δ passed to a parameter of
another name"). After the move:
- `net/giveup.rs` `give_up` counts 0, so its row is deleted and
  `ALLOWED_COUNT_MAX` drops from 15 to 14 (a shrink);
- the comparison now lives in raptorpath-core, which no engine scan reads.
  Its guard there is the moved continuity tests, which is CLAUDE.md's core
  rule.

### 1c. Engine-side proof for the crossings

CLAUDE.md requires three proofs for an engine step: decision pins, the host
ns bench, and a §41c guard (plan id `g41c`), which is waived only for an
identical release sha. At λ = ∞ the verdict never fires, so preset traces
cannot see a broken move. So:

- **Before the moves** (its own commit, on the untouched tree): a
  `giveup_trace_pin` in the `decision_trace_pin` pattern. It runs a scripted
  input sequence through `give_up`, `lambda_star`, `FlowDelay` and
  `Verdicts`, at μ ∈ {0, finite} and with 1 and 2 terms, and records a
  digest of every output. It also adds a per-verdict ns bench for `give_up`.
  - `sim_delivery_price.rs` (λ = 0; N = 1 floor, lost tail, N = 2 live first
    copy) stays the finite-λ mechanism witness. It asserts the mechanism,
    not identity, so it does not replace the pin.
- **The executes witness** at the named points: `[GIVEUP-L]` prints λ* at
  every verdict at every λ, λ = ∞ included, and since fix-giveup-shares
  `[GIVEUP-NS]` separates the empty-share verdicts. The pin's call count is
  the witness inside the tests.
- **binid.** `raptorpath/Cargo.toml` is in `binid.yml`'s paths, so the commit
  that adds the core dependency triggers it. If `.text` or `.rodata` move,
  the commit carries `binid: expected-change <reason>` and the batch runs
  one g41c guard.

### 1d. H: an identity and a bounding test

- **Delete `H_f`.** Paper §3.8.1 says the floor term is F and that the rule
  needs no second one. The model's `FLOOR_HOLD_S = 0` has only "Q-V5
  default" as provenance, so it is an unexplained constant (owner rule
  2026-12-23).
  - `release_at(t_det, H, t_floor)` becomes min(t_det + H, t_floor). The
    output is the same, so this is an identity.
  - The signature change reaches `knob_release_at` (`lib.rs:57`), its page
    caller, `released_by_hold`, the `release_at` rows of `knob_vectors.txt`
    and `gen_knob_vectors.py`. The vectors are regenerated without the h_f
    column. Their values are unchanged, but the file changes.
- **Bounding test** (raptorpath-wasm). On scripted arrivals and floor
  passes at H ∈ {0, 0.02, ∞}, the `Consumer` release times must equal
  §3.8.1's expression at one flow, max(t_avail, min(F, t_rel(k − 1), t_det +
  H)), written in the test from the paper.
  - It bounds the divergence "per-flow scope not modelled", which gets a
    paper §11.3 row.
  - 0.02 s is the H slider's existing mid point (u = 0.5), not a new
    constant.

### 1e. Named points: one engine table, one test that holds the model to it

A raptorpath-wasm test `named_points_match_the_engine_table` takes
`include_str!` of `raptorpath/src/control/fec_rate.rs`, parses the three
`NamedPoint { zeta, order_hold_s, delivery_price }` literals, and asserts the
model's table equals them: δ = 0.5/ζ, H and λ for each of bulk, auto and
realtime. The model's table grows from δ only to (δ, H, λ):
- **λ.** The constructor's `delivery_price: Option<f64>` with `None` takes
  the hint's point, the same way the engine's `config::resolve` does
  (unset → named point). This is a number per hint, not a branch
  downstream.
- **H.** The alias carries it too. H is consumer-only output, so no sender
  golden can move.
- **The page** gets the points through a wasm export `named_point(hint) →
  [δ, λ, H]`, so its JS `POINTS` stops being a third table.

## 2. What replaces ρ in the model and on the page

### 2a. Model (`lib.rs`): ADR-0098 and lambda-prereqs §7.2, as written

- **Constructor.** `custom_rho` is replaced by `delivery_price: Option<f64>`
  (§1e). λ must be in [0, ∞]; NaN or a negative value is an error, as in
  `config::resolve`. The `.clamp(0.9, 1.0)` goes. The sim keeps μ =
  `math::mu_of(λ)`.
- **The resend site** (:2370–2400). `knobs::resend_admissible` (L2) is
  replaced by the λ law. Paper §3.9 takes the verdict after the loss test
  and the path pick, so here it comes after the P_lost draw and
  `best_correction_path`:
  - d̄ comes from `core::FlowDelay`, fed at every first send with
    (t_send1 − h_seq) + ô_p1;
  - d(s) = (now − h_seq) + ô_p′;
  - `core::give_up(μ, δ, &terms)` decides. A seq given up enters
    `core::Verdicts` and leaves `lost_pending`;
  - `given_up` counts it, and the finish term keeps `given_up`.
- **The floor.** `update_floor` passes s while s is acked or s ∈ V, using
  `Verdicts::floor` over the model's ack view. That replaces
  `seq_protected`/`knobs::protected` (lambda-prereqs §7.2). The
  `commit_below_floor` resolution is unchanged.
- **T.** L1 `intake_expired` and `dequeue_expired` stay at T = ∞, because
  λ v1 has no intake scope (lambda-prereqs §7.2). The constructor keeps
  `lifetime_s` until the owner rules on T (§5), but **no named point, page
  path or gate passes a finite T**, so the finite-T × finite-λ corner is
  not a model point (the ρ × T rule of plan §3.3).
  - L2 `resend_admissible` and `protected` lose their only readers, so they
    are deleted with their vectors and their `knob_deny.rs` PINNED entries.
- **Deleted:** `rho`, `giveup_budget`, `shed_budget_residual` and their
  exports, `get_giveup_budget`, `get_giveup_residual`, `get_rho`,
  `get_giveup_deadline` as a give-up age (D(δ) stays a span law through
  `span_deadline_d`), and the ρ < 1 tests.
- **New readouts:**
  - `get_judged()`: verdicts taken, the executes witness, nonzero at λ = ∞;
  - the λ* list behind the page's give-up curve.
- **Kept untouched:** math's `TriangleMode`, `compute_delta` and
  `solve_*_rho`, because paper §4.10 keeps (t_tail, ρ, r) as a model
  coordinate. With main's page gone they lose their page reader. Deleting
  their wasm bindings belongs to roadmap `model-delete-dead-laws`.

### 2b. Page: the knobs page becomes the one page

- **Carrier.** `knobs-visualizer.html` is renamed to
  `interactive-visualizer.html`, and main's ρ page goes (plan §3.2).
  - `test_knobs.mjs` folds into `test_visualizer.mjs`, and
    `test_knobs_ui.mjs` into `test_visualizer_ui.mjs`. The two lines at
    `build_visualizer.sh:470–474` go.
  - Every test CLAUDE.md names keeps its name, so `tools/ci/ledger_check.py`
    gate 3d stays green without an owner edit to file names.
  - The "PROPOSAL" title and its gate check go.
- **Dials:** δ (unchanged), **λ** (new), H (unchanged). The T slider and
  its readouts leave the page (§2a).
- **The λ slider** is linear in μ = 1/(1 + λ) ∈ [0, 1], and its label shows
  λ = 1/μ − 1.
  - μ = 0 is λ = ∞ by IEEE, the named point; μ = 1 is λ = 0.
  - The law is affine in μ (§3.9), so the slider needs no scale constant.
    It does not copy the T/H map's 0.4 or 0.02.
- **Named points:** one row of three buttons, Bulk, Auto and Realtime.
  Each writes (δ, λ, H) from the `named_point` export and nothing else.
  - The δ-only buttons stay.
  - Realtime call, Buffered video and Object API leave the row. They are
    three-knobs §13.3 points, which the engine table does not have. Every
    position constructs the one `"continuum"` string with numbers. There is
    no highlight on λ or H, because one would need a comparison.
- **Symbol.** The workload slider, its tooltips, the gate strings
  (`test_knobs_ui.mjs:278` "lambda = inf") and `Knobs.load`'s doc comment
  call offered load λ. Paper §2.1 writes λ_in for the offered rate and keeps
  bare λ for the delivery price, so they become λ_in.
- **Triangle panel:** omitted (plan Q-V4 default; the knobs page never had
  it).
- **Readouts:** given up, judged, the delivered share σ_dlv, and the λ*
  curve (the share of judged resends with λ*(s) > λ, the paper's give-up
  curve).

## 3. Gates

| gate | today | after |
|---|---|---|
| `test_visualizer.mjs` | δ ±2 % law continuity and monotonicity through every preset; Bulk sim continuity; the ρ checks in §4 and §7d (`reliability >= 0.90`) | **δ:** unchanged. **λ at the named points** (all ∞, μ = 0): lambda-prereqs §7.3's one-sided test. The run must be identical at μ = 0 and at μ = 0.98·μ_safe, where μ_safe = 1/(1 + max λ*(s)) is read off the μ = 0 run's own judged seqs, so no constant is added; 0.98 is CLAUDE.md's ±2 %. **λ monotone:** asserted at law level through the core function; sim give-ups are reported, not asserted, because resends feed back. **The ρ checks and their 0.90 bound** (no provenance) are replaced by the absolute law witness: every give-up has λ*(s) > λ, and every judged resend has λ*(s) ≤ λ. The knobs engine-block checks fold in. |
| `test_visualizer_ui.mjs` | ONE hint string at every dial position including ρ < 1; the ρ budget panel checks :217–384 | ONE hint string at every (δ, λ, H) corner, with finite λ, λ = ∞ and H = 0 among them. It also asserts that `lifetime_s` is ∞ and `custom_rho` is absent at every position. The ρ panel checks go and the knobs UI checks fold in. The page deny check (`test_knobs_ui.mjs:681–692`) extends to λ/μ variables: no comparison, no `isFinite`. |
| `test_continuum_one_law_across_the_dial` | ρ leg at the Bulk end (`get_reliability() >= 0.90`); T = ∞ identity across the three presets | **λ leg:** at the Bulk end, on the outage cell at a finite λ, `cum_decoded + given_up == num_source` plus the absolute law witness. The λ = ∞ identity across the presets replaces the T = ∞ one. The Realtime-call T nudge leg goes, because no named point has a finite T. |
| `test_named_hints_are_points_on_the_continuum` | F2: ρ = 0.95 honoured at every alias | F2 at a finite λ: every alias equals `continuum@δ(hint)` at that λ. |
| `knob_deny.rs` | T and H compared only inside the PINNED `knobs.rs` laws | Adds the `delivery_price` and `mu` identifiers, which may only be passed to `math::` or `core::` calls. `resend_admissible` and `protected` leave PINNED. |
| raptorpath-core `deny_list.rs` + wasm32 check | an empty crate | must pass with `core::giveup` (nothing in it is a banned token) |

**New tests:**
- **Model N = 1 and N = 2 absolutes.**
  - Compute λ_edge(p′) = δ·(d_resend(p′)/d̄ − 1) − 1 (§3.9) from the
    model's own d_resend and d̄ on the 1-path golden cell
    (`GOLDEN_CELLS[4]`) and on `TWO_PATH`. Do not use the literals 99, 61.5
    or 180.
  - Assert that the resend set flips at each edge under a ±2 % μ nudge
    around it: N + 1 bands.
- **Executes witness.** `get_judged() > 0` on every λ gate row, λ = ∞
  included.
- **A finite-λ cell.** Use the existing outage row of `test_knobs_golden`
  (0.3 s at 0.3 s, at T = ∞).
  - An outage stretches d_f(s), so λ acts continuously there (paper §3.9,
    "Degenerate"). The default unqueued cell is band-stepped (ledger C14).
  - The ±2 % μ test at a finite named point lands with (c), when Realtime
    gets λ_RT.
- **The H bounding test** (§1d) and `named_points_match_the_engine_table`
  (§1e).
- **Engine:** `giveup_trace_pin` and the verdict ns bench (§1c).

## 4. Goldens (predictions)

| set | at the conversion (λ = ∞ at every point) | at (c) (Realtime λ_RT) |
|---|---|---|
| six main rows `test_multipath_n1_identical_golden` | **unchanged.** All six run at ρ = 1, where the budget is 0 and nothing is given up. λ = ∞ gives μ = 0, so G > 0 and nothing is given up. Those rows run at T = ∞, so `protected` was always true and the floor passed only acked seqs; the V-floor with V empty does the same. H in the alias is consumer-only. | the two `realtime` rows take λ_RT through the alias. **Re-capture if they move**: they move only if λ_RT is below that cell's band edge. `GOLDEN_CAPTURE=1` goes in (c)'s model commit. |
| `test_knobs_golden` (5 rows, T = 0.4, hint "realtime") | **re-captured.** The rows are rebuilt at T = ∞ with explicit λ (∞, and one finite λ on the outage row). L2 and `protected` no longer exist, so a T = 0.4 row cannot be reproduced. `build()` passes λ explicitly, so these rows do not follow the alias. This is the deliberate model change, `GOLDEN_CAPTURE=1`, in its own commit after the identity gates pass. | unchanged (explicit λ) |
| `tests/knob_vectors.txt` | the `resend_admissible` and `protected` rows deleted; `release_at` loses h_f (values unchanged) | unchanged |

Verify with GOLDEN_CAPTURE unset, in Docker per dcargo.sh:
- `cargo test -p raptorpath-wasm test_multipath_n1_identical_golden`, and
  the whole `-p raptorpath-wasm` suite;
- `bash raptorpath-visualizer/build_visualizer.sh` (wasm-pack, the core
  wasm32 + deny check, every mjs gate).

If a main golden moves at the conversion, the prediction has failed and
that is a finding: the resend-site or floor wiring changed behaviour at
λ = ∞. Fix the wiring; do not re-capture.

## 5. Commits, order, effort, owner items

**Order:**
1. the paper commit;
2. the engine crossings, after `rho-seat-delete` merges, because it
   rewrites `giveup.rs`;
3. the model and the page, before (c);
4. (c)'s own model commit.

No commit is both E and M, and each crossing is its own commit.

| # | kind | commit | proof | effort |
|---|---|---|---|---|
| 1 | doc | Paper §3.9 gains "The model" (the λ law at the model's resend site, the V-floor replacing `protected`, T held at ∞ on every named point). §11.3: the give-up-budget row's model clause becomes "the shared core law"; new rows for H's per-flow scope (bounded) and `one_way_us`'s saturating clamp. Ledger: the M04 verdict, and a model note on C14. | doc build, `ledger_check.py` | 0.5 d |
| 2 | test (engine) | `giveup_trace_pin` + the verdict ns bench, captured on the untouched tree | — | 0.5 d |
| 3 | E | math: `mu_of`, `give_up_ratio`, `lambda_star_of`; the engine calls them | release `.text` + `.rodata` hash; the pin; the ns bench; giveup tests; `sim_delivery_price.rs` | 0.5 d |
| 4 | E | raptorpath-core `core::giveup` (§1b); the engine depends on core and re-exports; the hint_deny_list row deleted, ceiling 15 → 14 | as 3, plus the moved tests in core, the core wasm32 + deny check, binid | 1 d |
| — | VM | **one g41c guard for 3–4, only if** the release sha differs (with `binid: expected-change`) | §41c rows | 0 or 1 session (≤ 5 h) |
| 5 | M | wasm: H_f deleted (vectors regenerated) + the H bounding test | goldens unchanged | 0.5 d |
| 6 | M | wasm: the alias carries (δ, H, λ), `delivery_price: Option`, the `named_point` export, `named_points_match_the_engine_table` | goldens unchanged | 0.5 d |
| 7 | M | wasm: depends on core; the λ law at the resend site; the V-floor; L2 and `protected` deleted; ρ code and tests deleted; new readouts; the λ and N tests (§3) | main goldens unchanged (prediction); the wasm suite; the continuum test | 2 d |
| 8 | M | `GOLDEN_CAPTURE=1` for `test_knobs_golden` (rows rebuilt at T = ∞ with explicit λ) | identity gates green first | 0.25 d |
| 9 | M | page: knobs page → `interactive-visualizer.html`; the μ-linear λ slider; three named points from the export; T leaves the page; λ_in rename; gates folded into `test_visualizer*.mjs`; `test_knobs*.mjs` and the old page deleted; build script | `build_visualizer.sh` green | 2–3 d |
| (c) | M | inside (c): the engine's λ_RT, read by the model through the alias (step 6's test fails until the model's copy matches); the ±2 % μ test at λ_RT on the outage cell; main `realtime` rows re-captured if they move | the gates | 0.5 d |

**Total:** about 8–9 worker-days, plus at most one VM session.
- Steps 2 → 3 → 4 run in sequence on the engine.
- Steps 5 and 6 touch only wasm, so they can run beside 2–4.
- Step 7 needs 4 merged, and steps 8 and 9 follow 7.

**Owner items:**
1. **CLAUDE.md wording** (only the owner can change it). These items of
   claude-md-rho-wording.md remain after (b):
   - **#3** the threshold rule;
   - **#4** the independent dial (its clause "survives only in the L0
     model" becomes false at step 7);
   - **#6** recorded debt;
   - **#7** the UI-gate line "ONE hint string at every dial position
     including ρ < 1". Proposed after step 9: "ONE hint string at every
     dial position, including finite λ and H = 0";
   - **#8** the core rule: δ, λ or H, plus λ = ∞;
   - **#10** the class A list.

   Once step 7 lands, the model has no ρ dial, so the "(or on ρ, where the
   L0 model still has it)" parentheses in #3, #6 and #10 drop. These edits
   ride the push that carries step 9. The file names in the gate paragraph
   stay valid (§2b).
2. **Unblocking `model-viz-three-knobs`.** The node is owner-touched and
   blocked, and it carries steps 5–9 (meas-triangle-proof criterion 3).
   Its open defaults carry over unless the owner says otherwise: R on a
   fixed rttvar, link controls hidden, the Q-V4 triangle omitted.
3. **Whether T is superseded** (model-three-knobs is parked: "the owner
   decides"; owner 2026-12-25: "T remains only as an optional
   application-set cap"). This scope holds T at ∞ on every named point and
   path, so it does not block.
   - If T is superseded, one identity M step deletes L1, `dequeue_expired`,
     `within_lifetime`, `lifetime_s` and their vectors (about 0.5 d).
   - If T is kept as a cap, T × λ needs its own derivation before any
     finite T returns: ADR-0098 decision 8 refused two deciders on one
     hole.
4. **λ_RT** (model-user-realtime-lambda). It gates only (c)'s model
   commit.
