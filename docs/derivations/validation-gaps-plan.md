# Why the tests missed the formula defects, and what to add

Roadmap node `meas-validation-gap-review`. Review of the testing and review setup on main `0c33af95`, 2026-12-01. Read-only: nothing here is built. The first version is kept as `work\plan.before-review.md`.

**Revised 2026-12-01 after an independent review.** The review re-ran the SHOWN seeds it checked (`scratchpad\advrev2\plc_rows.rerun.out`, `q3.rerun.out`) and they reproduce; the root causes stand; the gates were not ready for the roadmap. Struck text is the original; each change carries an "After review" note. The roadmap nodes are in `plan-nodes.md` beside this file. Two later rounds the same day are marked "Corrected" (the probe table of gate 6a, re-read after the in-flight worker's trace) and "After the coordinator's decision" (the roadmap edges). Main has moved to `1adeeb14` since (ledger corrections merged): E06 now reads DISHONEST-INPUT(c8, no-copy arm) and C13's `loc` is fixed.

Sources: `ledger-plan\LESSONS.md` and the nine group docs, `inflight-count.md` (branch `inflight-diag`), `bbrgp\bbr-c2-goodput.md`, the CI workflows and their run history, `test-detection-plan.md` (the first plan of this kind, 20 Nov), the law ledger, the measurement discipline.

## 0. Short answer

~~Four~~ Five causes explain nearly all of today's findings. *(After review: cause 5 added.)*

1. **Almost every gate we have is differential.** binid, the A/B merge guard, the golden fingerprints, the mutants baseline, `pinned_owed.txt`, the ρ deny ratchet and the expected-failure job all answer "did something change?". Today's defects were all in the baseline, on both arms of every A/B. Nothing compares an engine quantity with an independent truth: fed loss against wire loss, the in-flight count against what is outstanding, delivered rate against the link.
2. **Tests check the code against the model its author wrote**, at the parameters the author picked. The in-flight ledger model ran at 8 symbols per batch; the engine sends 1. The BBR test asserted the estimate b̂, not delivered rate. Pure-function pins pass on every pinned law.
3. **Signals existed and nobody read them.** `find_t_cut` mutants sat in the baseline since 20 Nov while CLAUDE.md claimed a bounding test. The seat-coverage nightly was red nine nights running (21–29 Nov), each time on its shed-site step. 104 pinned or never-run cells sit on an owed list. The Bulk-only guard is a known gap, still state `next`.
4. **One author, no reproduction.** The ledger was written in one audit pass with no second reader (I did not trace its authorship further). Today's nine derivation docs, each by one author, carry 321 struck-through claims after one independent review each (23–55 per doc). One "red today" test was green on main when run. One fix candidate failed at 32 seeds.
5. **After review (2026-12-01).** **The rules already existed and were followed by hand.** Rule 1 (prove the mechanism ran), rules 17 and 18 (shape test, bind gauge), formula first, and "no engine merge on a Bulk-only guard" would each have caught something here. None leaves an artifact that a check reads, so each held only where someone remembered. A gate written as one more rule repeats this. So every gate below now names **the artifact CI inspects**.

Not everything is new: the ledger, begun on 13 Nov, already lists 74 of its 87 rows as non-OK. What is new today is that each row was derived and re-measured, and that the ledger itself was wrong in about 35 places, one of them an OK.

What worked today is the method: formula first, numbers recomputed from stored logs by a second agent. The plan makes that the landing gate, and adds absolute checks.

## 1. Root causes per defect class

| # | defect | check that should have caught it at landing | why it did not exist or did not fire |
|---|---|---|---|
| 1 | In-flight count never charges recovery traffic; reads 33–37 against about 2 000 at c2 (E15) | Count against true outstanding on a cell with loss; a closed account (charges = releases, no release into an empty count) | The model test ran at 8 symbols per batch and asserted `releases_wasted == 0`, false at the engine's 1. The charge sat behind a default-off arm; the arm had tests, the default did not. `infl=` was printed and compared with nothing. The guard is A/B and Bulk-only |
| 2 | Loss feed counts send-buffer evictions as wire loss, 1.26–2.12 × at c8 (E06, ledger OK) | Fed loss over `[TRUTH]` loss per leg, on every battery row | The ratio was read once, on arms with copies. Main then shipped no copies (S06 delete) and the OK was never re-read. The ratio lives in three stage parsers, not in a standing scorer. A ledger OK carries no binary and no date |
| 3 | Smoothed RTT applies its 1/8 gain per sample at 1–80 kHz, so it remembers 7.5 samples, far less than one round trip (E01) | A stated memory for every estimator (how many round trips it averages), tested at the engine's real sample rate and gauged | The gain is cited and follows RFC 9002's practice; the RFCs leave many samples per round trip open. What had no provenance was the property the readers rely on, "smoothed over round trips". No test or gauge reads the clock's memory; unit fixtures feed a handful of samples |
| 4 | Laws pinned at a clamp: repair window, span width, store flat in δ (F01, S02, C06, C08, R07) | Bind-fraction gauge per clamp, on post-boot ticks, with a threshold (rule 18) | The check exists (20 Nov) but reads archives of one era only, and grandfathered 122 cells (104 still owed). Whole-run gauges include the boot ramp. A second cap can set the same number (R07). Tests pin the function, and every pin passes |
| 5 | A law or branch that never ran on a measured row (E02's revival branch; default-off arms) | An executes counter per law, non-zero on a named cell | Rule 1 covers the mechanism under test of a battery, not every law on the path. Seat coverage is report-only |
| 6 | CLAUDE.md claims a bounding test for `find_t_cut`; none exists; mutants survive (C13) | A mutation gate on the function, or a check of the claim | The baseline grandfathered 486 survivors; the job fails only on a new one. `find_t_cut` was left for a "next pass" that did not come |
| 7 | About 35 ledger entries contradict the code or the data (stale `loc`, missing PINNED tags, `gauge: no` where a gauge exists) | Ledger-against-code check in CI; a second reader per row | One author. Line numbers drift. `render.py --check` and `ledger_cover.py` are not in any workflow. Rows are not re-read against new batteries |
| 8 | Our BBR (a candidate arm, not the default) loses about 1.2 % goodput at c2: window from a jitter-floor min RTT | Host or sim test of delivered rate against the link rate on a jittery path | The host test asserted b̂ ≥ 0.9·L, an internal max filter, never the outcome. The VM guard scored on §48b's rows did fail on c2 goodput (status §41d, p ≈ 0.002), but a guard gives a label, not a located defect; whether that earlier cost is this defect is not shown |
| 9 | Stale-backlog utility chosen after reading the runs | Registration (cells, seeds, utility, prediction) before data | The pre-registration protocol covers VM sessions only, not the toy or the sim |
| 10 | First drafts wrong: anchors taken from the form's own output, "red" claimed by reading, tests green by construction, medians quoted as per-tick | A fresh agent that reproduces a number; red shown by running | Review was optional and read prose. The `defects` CI job checks only `#[ignore]`d tests |

## 2. Why the detectors we already have stayed silent

`test-detection-plan.md` (20 Nov) built most of its steps. They work for their class (stuck recovery states, flaky tests, unwired config). They do not reach today's class.

| detector | why it missed today's defects |
|---|---|
| Unit pins, `law_shape`, `formula_agreement` | Compare the code with the model. Both carry the same error |
| Merge guard §41c/41d | A/B: a defect on both arms passes. Bulk only, so it sees no repair slot (`meas-guard-bulk-blind`, still `next`) |
| binid, golden fingerprints | Detect change only |
| Pinned-law check | Frozen at the s51b/s51e archives; the eight log sets committed since 21 Nov (vmb1, hoff68 to 68v, bbr48b) are not read. 104 cells owed, no owner or date per line. Whole-run shares |
| Seat coverage | Report-only table. Shows execution, not correctness. Red nine nights on its shed-site rule (the one log I read, 29 Nov: a stale `miss_reason`) |
| Mutation testing | `raptorpath-math` only (`raptorpath-core` is empty). Rows 1, 2, 3 and 8 live in engine code. Baseline of ~~381~~ 380, weekly |
| Recovery account (ADR-0081) | One identity (store seqs). The in-flight count has no account |
| Engine sim (nine test files) | Asserts completion and frontier. No estimator is compared with the sim link's truth. FIFO link, 1 ms steps, 60 s wall |
| Recovery model (stateright) | Hole lifecycle only |
| ρ deny test, visualizer gates | Mode switches only; no test yet covers hint or δ comparisons in the engine |
| Law ledger | A document, not a check. `render.py --check` and `ledger_cover.py` run in no workflow. A verdict names no battery or binary and is never re-read |
| Pre-registration, rules 1–19 | VM only. Followed by hand |

## 3. The gates

Ordered by defects caught per cost. "Seed" is the defect the gate must catch to count as working: red on main, green on the fix. **SHOWN** means an output already exists that shows it red. **NOT SHOWN** means it is my reading, and the first task is to run it. The engine is frozen until plan 69 ends, so gates 1–5 change no release bytes and need no VM.

**After review (2026-12-01).** Four rules now hold for every gate.
- **An artifact, not a promise.** Each gate names the file or run that CI inspects. A gate that can be ticked without work is not a gate.
- **An exemption carries a roadmap node and a date.** A ledger verdict never turns a check green. A line fails when its node is done, when its row no longer reproduces, or at 60 days (the limit is an owner call).
- **The proposer never writes the verdict.** The author of a derivation, a fix or a ledger row does not write its review verdict or its ledger verdict.
- **Every threshold states its noise floor** (table in section 3b).

### This week

**1. Review that reproduces (process).**
- Rule: no derivation, registration, diagnosis, fix candidate or ledger verdict (OK included) is recorded until a fresh agent, given the document and the raw data but not the author's summary, has (a) recomputed at least one headline number per row with its own script, (b) run every test the document calls red and pasted the failing output, (c) answered a fixed checklist. The author then strikes and corrects, as today.
- Checklist (from `LESSONS.md`): Is each anchor from a source other than the form under test (closed form by hand, RFC sequence, wire truth)? At what parameters does the engine really run this (cite a stored row: symbols per batch, sample rate, N)? Can each test fail (name the fix-independent mutation that turns it red)? One dial per test? Per tick or a median of medians? Which clamp set the number? Does the falsifier's range lie inside what the law can output? Does "never" rest on every archive or a subset? *(Added 2026-12-01: which endpoint and which sender printed this line?)*
- Catches: rows 7, 9, 10, and found rows 2 and 3 today.
- ~~Cost: one reviewer run per document (today: eleven in a day). Enforcement: the ledger row gets `reviewed: <sha of the review notes>`; gate 3 fails a verdict change without it.~~ *(After review: the enforcement is replaced, see the note below.)*
- Cost: one reviewer run per document (today: eleven in a day), plus about 2 days for the checks below.
- ~~Seed: give a fresh reviewer `ledger-plan\inputs-work\inputs.before-review.md`; it must find that E06 is not OK. **SHOWN** once (today's review found it); repeat it once blind to know the protocol, not the reviewer, did it.~~
- **After review (2026-12-01).** As written the gate could be ticked without work: a `reviewed:` field proves nothing. It becomes:
  - **Artifact CI inspects:** `docs/reviews/<doc>/review.yaml` with the reviewer's scripts and outputs beside it. The manifest names the document's blob sha, each script, its input archive with sha256, and each output's hash. CI re-runs the scripts on the stored logs and compares (`tools/ci/review_check.py`, `tools` job).
  - **The reviewer writes the verdict line** (`stands`, `stands with corrections`, `does not stand`) in that manifest, in a commit that does not touch the document. All commits come from one git user, so CI can check the separation, not the identity.
  - **One planted wrong number per document.** The coordinator (not the author, not the reviewer) changes one headline number in the copy the reviewer reads, and commits `sha256(line, true value, planted value, salt)` first. The review counts only if its findings name that line. CI checks the reveal against the hash and `found: true`.
  - **Corrected text is re-read.** Each finding lists the phrase it overturns; CI greps the document outside struck text. Live case: `ledger-plan\inputs.md` line 384 still says "E06 is honest and blocks nothing" after the review found the opposite.
  - **Recall is measured.** The before-review copy is kept from now on. `tools/ci/review_recall.py` reports, per document, the claims struck at the first review against those struck later. No threshold yet: there is no floor to set one from.
  - **What needs a review is decided by a script** (section 4, "routine work").
  - Seeds: `inputs.before-review.md` must yield "E06 is not OK" (**SHOWN** once, today); the line-384 phrase must fail the grep (**SHOWN**: the line is there); a manifest with a plant not found must fail (**NOT SHOWN**, fixture).

**2. Truth ratios on every stored battery (Python, stored logs).**
- One script, `tools/l1/truth_check.py`, run by every scorer's smoke and by CI over the committed archives. Per row and leg: fed loss / `[TRUTH]` loss within [0.9, 1.1]; in-flight count against outstanding where both are printed; each clock a law reads over the wire RTT. ~~A ratio out of band fails the row's witness and needs a ledger verdict, exactly as a pinned cell does. Bands are set from the stored spread of rows known good and are labelled post hoc until a fresh battery confirms them.~~
- Link utilisation and idle time are printed beside them, reported only: a 1 % goodput shortfall sits inside the session drift rule 3 names, so row 8 is not this gate's to catch (gates 6 and 8).
- Catches: ~~rows 1, 2~~ row 2 *(after review: row 1 is printed here and caught by gate 6)*; later any dishonest input a battery prints with its truth.
- Cost: about 2 days. Tier-A CI, seconds on a committed summary (the pattern of `pinned_summary.json`). No release bytes, no VM.
- ~~Seeds: E06 on `vmb1/sa-diag-ld.tgz` c8 S2 leg 0, 12 of 12 rows at 1.26–2.12, arms with copies at 1.00 (**SHOWN**, `inputs-work\plc_rows.out`). E15 on `bbr48b` c2, 33–37 against about 2 000 (**SHOWN**, `handoff/q3_out.txt`; c2 only, the other cells print no outstanding count).~~
- **After review (2026-12-01).** The struck rule repeats cause 3: E01 and now E06 carry a verdict, so their ratios would have gone green on day one, as C06 and C08 did on the owed list.
  - **No verdict silences a ratio.** An out-of-band row class passes only while it is on `tools/l1/truth_owed.txt` with an open node and a date.
  - **A dishonest input voids what is drawn from it.** The scorer labels every clause of a law that reads an out-of-band input `NEEDS-MORE-<node>`. No mechanism verdict and no guard PASS is drawn from such a row. One exception: the guard of the change that fixes that input, scored on the ratio itself. Consequence today: at c8 on main (no copies), clauses of the laws that read fed loss (E07, E08, the rate law) cannot score until `rate-defect-loss-feed-local-drops` is fixed.
  - **One band rule:** per row and leg, the ratio lies in [0.90, 1.10]. Per row, not per median: c8 S2 leg 1 has one row of twelve at 1.28 with a median of 1.00, and that row is the same eviction mechanism at a smaller size (`full=` up to 1 352).
  - **Noise floor:** 0.99–1.01 on the 66 honest leg-rows of VM batch 1 stage A (c2 all arms, c8 arms with copies). The ledger quotes 0.95–1.03 for earlier batteries (not re-read by me). The band is twice the widest of these. It is post hoc until a fresh battery confirms it.
  - **A ratio with no honest reading has no band yet.** In-flight count over outstanding and each clock over the wire RTT are printed `UNBANDED`, each with a node and a date (the count gets its floor from gate 6's cell). They are not scored here, so E15 is gate 6's seed, not this gate's.
  - **Artifact CI inspects:** `tools/l1/truth_summary.json` and `truth_owed.txt`; and `tools/l1/archives_manifest.py --check`: every archive under `docs/l1-raw` is in a summary or on a named exclusion list (shared with gate 7).
  - Seeds, three: c8 S2 leg 0, 12 of 12 rows at 1.26–2.12, red (**SHOWN**, `plc_rows.out`, re-run by the review); the leg 1 row at 1.28, red (**SHOWN**, same file); the 66 honest leg-rows, green (**SHOWN**, same file). E15's 33–37 against about 2 000 is printed, not scored (**SHOWN**, `q3_out.txt`, re-run by the review).

**3. Ledger and claims checked in CI, with a reader for what is left over.**
- (a) Wire `render.py --check` and `ledger_cover.py` into the `tools` job (both pass today; neither runs in a workflow).
- (b) New `ledger_check.py`: every `loc` resolves to its named symbol (better: drop line numbers, keep `file::fn`); every test a row or CLAUDE.md names exists; every `gauge: yes` names a token found in the source; a verdict carries the battery and binary it was read on. An OK row names the standing ratio or gauge (gates 2 and 7) that re-reads it on each battery; an OK row with none is printed "OK, unverified" (the renderer counts 9 such rows today). No expiry keyed to file changes: `net/mod.rs` changes with most commits, and the flag would always be up.
- (c) `tools/ci/residue.py`: one page with the size and oldest entry of the mutants baseline, `pinned_owed.txt`, both quarantine lists, the 46 ignored tests, NOT-SHOWN seeds. Every line on those lists needs a class, a roadmap node and a date; a line without them fails after two weeks. A scheduled job red on main for two nights fails tier A.
- Catches: rows 6, 7; cause 3.
- Cost: about 2 days. Tier-A CI.
- ~~Seeds: the stale `loc` lines of `recovery_laws.rs` listed in `C.md` item 12 (**NOT SHOWN** as a check; the lines are verified stale by the reviewer). The `find_t_cut` claim against the baseline (**SHOWN**: 20 baseline lines). The nine red nights (**SHOWN**, run history; all nine failed the shed-site step).~~
- **After review (2026-12-01).**
  - 3b as written misses both stale CLAUDE.md claims: neither names a test. So **each CLAUDE.md enforcement bullet names `path::test` and the workflow that runs it**, and `tools/ci/claims_check.py` checks the test exists and the workflow runs it. **An "owed" item carries a node id and fails when that node is done.** The bullet format is the owner's call (CLAUDE.md is the owner's file).
  - A test a ledger row cites must exist in a `.rs` file on main, or the row says `branch:` and is listed as unmerged.
  - Live cases from the reviewer's prototype, as fixtures: G02 cites `sack_release_step_is_bounded` and no `.rs` file has it (**SHOWN**; I re-checked on `1adeeb14`); K10 cites code and tests that exist only on BBR branches (**SHOWN**: its `loc` is `github/bbrrs-r3`); C13's `loc` said line 1213 with the function at 1289 (**SHOWN** on `0c33af95`; fixed on main since). CLAUDE.md's `find_t_cut` bounding test and its "owed" deny test (**SHOWN** by reading: 20 baseline lines; `rho_deny_list.rs` is in `ci.yml`).
  - 3c numbers: the baseline holds 380 lines; 46 ignores carry a reason and 24 are bare. The "two nights" rule: main's nightly failed 2 of 11 single nights and never two in a row.
  - **Artifact CI inspects:** the ledger yaml, CLAUDE.md's bullets, the list files, the scheduled runs' conclusions.
  - New, same check (gate 12 below): units along ledger edges.

**4. Red shown red by running (CI, mostly existing).**
- The `defects` job already runs every test ignored with a roadmap node id and fails when one passes or does not build. Make it the only way to call a test red:
  - A red test lands first, in its own commit, ignored with its node id. The job shows it failing by an assertion on today's code. A document may say "red today" only with that run's id.
  - ~~The fix commit removes the ignore. A small check fails a commit that adds a fix and its test together, or un-ignores a test the job never ran red.~~
  - **After review (2026-12-01).** The commit-order check is dropped: CI sees only the push head. In its place, over the pushed range (`github.event.before` to head): a commit line `fixes: <node-id>` requires that node's defect tests in the list at the base and none ignored at the head. A fix without that line escapes; gate 1 asks for it.
  - **After the coordinator's decision (2026-12-01).** The same range check carries the merge rule for law fixes. A pushed range that touches non-test files under `raptorpath/src` and carries `fixes: <node-id>` fails unless (a) `raptorpath/tests/sim_truth.rs` exists at the head and is named in the `sim` job of `ci.yml` (gate 6a has landed), and (b) the commit carries `guard: <stored guard output>` whose scored file shows at least one off-Bulk stage with its execution witness (the form `meas-guard-bulk-blind` defines). A range that touches a function named in a ledger `loc` with neither `fixes: <node-id>` nor `no-law-change: <reason>` fails; that closes the escape named in the line above. It follows the `binid: expected-change` commit-line pattern. **Artifact CI inspects:** the commit lines, `ci.yml`, the stored guard output.
  - A test of a function that does not exist yet cannot be red; it is a new-function test and takes gate 1's independent anchor instead. "Red because it does not compile" or "red for a missing input" counts as not shown.
  - **After the delta review (2026-12-01).** The merge rule is its own node (`infra-gate-merge-rule`), blocked on the `file::fn` loc form and the off-Bulk guard form. It must define the range base as `binid.yml` does, read its lines anywhere in base..HEAD, tie the guard file to a candidate sha in the range, define "non-test file", require red tests on main in an earlier push, and give a third label for a default-off arm merged under a registration that predates the check, so plan 69's registered `gate-step2` merge is neither blocked nor mislabelled. It applies only to ranges after the check lands.
- Catches: row 10 (red by reading, tests green by construction). It also forces the fixture to sit where the defect is.
- Cost: about 1 day (the rule, ~~the commit-order check~~ the scanner changes). Pre-merge CI; no new build.
- ~~Seed: the G01 placement test claimed red, green on main (986 > 0 and 466 > 0) (**SHOWN**, `G-review` six-cell sim run): committed as a defect test, the job must fail on it.~~
- **After review (2026-12-01).** The scanner (`tools/ci/expected_failure.py`) has two holes.
  - It accepts any FAILED, so a panic on a missing input counts as red. **Each defect test names its expected failure message** (`"<node-id>: <text> | expect: <substring>"`), and the job requires that substring in the panic.
  - It silently skips a reason that does not start with a node id. The two tests on `inflight-diag` read `"red until model-fix-inflight-count lands ..."` and would be skipped. **Every `#[ignore]` must carry a reason with a known prefix** (a node id, `slow`, `bench`, `manual`, `needs-vm`) or the scan fails.
  - **Artifact CI inspects:** the ignore reasons and the job's own test output.
  - Done is a fixture in `tools/ci/test_ci_tools.py`, not a red job on main. Fixtures: a defect test that passes (the G01 shape, 986 > 0, **SHOWN** in `scratchpad\dk\out-greview`), one that fails with another message, a misplaced node id, a bare ignore.

**5. Mutation baseline: no claimed-tested function on it, and it shrinks.**
- (a) `mutants_compare.py` fails if a baseline line names a function that CLAUDE.md, a ledger `derivation` or an ADR says is bounded or tested. (b) Every baseline line is classed (equivalent, dead code with a delete node, owed with a node). (c) The baseline may only shrink, as `DEBT` does in the ρ deny test.
- Catches: row 6.
- Cost: 1 day for the rules; the triage of the ~~roughly 350~~ 348 unclassed lines is real work, spread over the nodes that own the functions.
- ~~Seed: `find_t_cut` (**SHOWN**: `replace find_t_cut -> f64 with 0.0` and `with 1.0` both survive).~~
- **After review (2026-12-01).** Order: (b) first, then (a); a claim check on an unclassed list only moves lines around. The baseline holds 380 lines, 32 classed by the rate-law triage. The gate ends with `find_t_cut` **deleted** (it has no reader; ledger C13, node `model-delete-dead-laws`), its 20 lines gone and CLAUDE.md's sentence removed. **Artifact CI inspects:** the baseline file and the claims of gate 3b. Seed: `find_t_cut` (**SHOWN**: `replace find_t_cut -> f64 with 0.0` and `with 1.0` both survive).

**6a. **After review (2026-12-01).** The first slice of gate 6 moves here.** It is `test-seams` and `sim` only, so the freeze does not block it.
- Cell pair: one path, the harness's default link (40 Mbit/s, 10 ms each way, 4 ms jitter), Bulk, reliable, source paced at 20 Mbit/s. Red arm: link loss 1.3 %. Green arm: loss 0, with the witness `retx = 0`.
- The parser selects the client's data sender: the `[DIAG]` lines whose cumulative source count (`cum=`) is above 1. The sim runs both endpoints in one process, so the log also holds the server's reply sender (see the correction below).
- Asserted on post-boot `[DIAG]` ticks: the in-flight count is at least the number of datagrams on the sim link at that instant (socket trace: data-direction sends not dropped, minus receives). That is a lower bound on "sent and not yet acked or declared lost", so it needs no band. An upper band waits for a measured spread.
- It lands as a defect test of `model-fix-inflight-count` with its expected message (gate 4): red on the lossy arm, green on the clean arm.
- **Artifact CI inspects:** `tests/sim_truth.rs` in the `sim` job.
- ~~Roadmap edge: no law fix merges before this slice and `meas-guard-bulk-blind`. `model-fix-inflight-count` has no prerequisite today (`plan-nodes.md`, section 3).~~
- **After the coordinator's decision (2026-12-01).** The two edges go only on nodes whose next step is the engine change itself. Of the 22 open law nodes in lane `host-cargo` that is one today, `model-fix-inflight-count` (`plan-nodes.md`, section 3, with the reason per node). For every other law fix the rule is enforced by gate 4's push-range check, not by roadmap edges.
- Seed: E15, **SHOWN in the engine sim as a red and green pair**, by two probes I ran for this revision. They are post hoc and not registered. Main `1adeeb14`, the existing `sim_determinism` child in Docker, env knobs only, no repo change, 20 s virtual, ticks after 5 s.

| cell | recovery sends | count (median) | on the wire (median) | count / wire, median [p05, p95] | ticks below 0.5 |
|---|---|---|---|---|---|
| paced 20 Mbit/s, loss 0, seed 42 | 0 /s | 58 | 29 | 2.05 [1.77, 2.36] | 0 of 60 |
| paced 20 Mbit/s, loss 1.3 %, seed 42 | 32 /s | 6 | 29 | 0.21 [0.07, 0.41] | 60 of 60 |
| unpaced, loss 1.3 %, default, seeds 42 and 7 | 896 and 887 /s | 12 and 13 | 443 and 441 | 0.03 [0.01, 0.05] both | 59 of 60 each |
| the same with `RWM_CHARGE_RECOVERY=1` | the same sends | 458 and 350 | the same | 1.04 [0.97, 1.35] and 0.79 [0.71, 1.10] | 0 of 60 each |

- **Corrected 2026-12-01** **(the in-flight worker's trace, `inflight-count.md` section 4.4 on `inflight-diag`; I checked it on my logs).** The table above is the re-read with the server's lines dropped. My first read kept them:
  - ~~count / wire 2.03, 0.21, 0.03, and 1.03 and 0.77; ticks below 0.5: 7 of 67, 67 of 67, 66 of 67, 7 of 67.~~
  - 9 of the 88 `[DIAG]` lines in each log are the perf server's reply sender (`cum=1/0/1`, `cwnd=10`, `src=0`, `infl=0`), printed every 2 s into the same log. They are not the client's count.
  - The ordering did not change. The clean cell and the charge arm no longer show any tick below 0.5.
  - The lesson for the gate and for the checklist of gate 1: a one-process sim mixes both endpoints' diagnostics, so a parser names the endpoint and the sender it reads, and a reviewer asks which process printed the line.

- Reading the table:
  - The clean paced cell reads twice the wire, as it should: the count also holds data whose ack is on its way back. With 32 recovery sends per second the count falls to a fifth of the wire.
  - The charge arm has no echo line in the sim log. Its witness is the count itself: both arms print the same `hand`, `tx` and `retx` on every tick, and the count reads 12 in one and 455 in the other. The wire count for the default arm is taken from the charge arm's trace on that ground.
  - ~~The 7 low ticks in every cell are the ticks at t = 6, 8, ... 18 s, where the count reads exactly 0. Not traced; the 2 s report task is the suspect. The slice must explain them or exclude them by name.~~ *(Corrected: those are the server's lines, see above. Nothing zeroes the client's count.)*
  - The charge arm is closer to the truth, not at it: on seed 7 it reads 0.79 of the wire (p05 0.71), below the lower bound this slice asserts. So the slice is expected red on the charge arm too at that seed; whether the full fix (charge every sequence and delete the leak guard) meets the bound is not shown.
  - The unpaced cell is not a stand-in for c2: 14.2-14.5 % of its data sends are dropped at the sim link's 500 kB queue, and it retransmits about 890 datagrams per second. An unpaced run with link loss 0 (probe 1) retransmits too, and its count collapses the same way. So "loss-free" is not a control; `retx = 0` is. Why the engine overruns this link by a seventh I did not trace.
  - `sout=` is not a denominator: it reads 4 800 to 8 000 against a store window of 2 048 in the unpaced cell. My first read of probe 1 used it and is superseded by this table.
  - One seed for the paced pair, two for the arm pair, 60 ticks each. That shows the seed exists; it is not a measured band.
  - Files: `work\probe1\`, `work\probe2\` (run scripts, logs, traces), `work\probe2_read.py` and `.out` (the first read is kept as `probe2_read.v1.py` and `.v1.out`). The wire count takes each packet of 1 000 bytes or more as one datagram.

### Next (after the freeze, or needing more work)

**6. Truth cells in the engine sim.** The sim link knows the truth: what it carried, dropped and delayed.
- A small fixed matrix: 1 path and 2 unequal paths, the three presets, loss with jitter. Asserted per LATE tick, absolute: in-flight count within a band of the datagrams between send and ack; fed loss within a band of the link's drop rate; smoothed and minimum RTT against the configured delay; goodput ≥ a stated share of the link rate for each congestion controller; and the in-flight charges and releases as a second closed account beside ADR-0081's.
- Catches: rows 1, 3, 8 (deterministic, so a 1 % shortfall is visible); row 2 if a cell fills quinn's send buffer; every later estimator.
- Cost: 3–5 days *(after review: the first slice, about 1 day, is 6a above)*. Pre-merge `sim` job (under 0.3 s per child today). `test-seams` only, so release bytes stay identical; binid proves it.
- Limits to state per cell (rule 14): FIFO link, 1 ms steps, 60 s wall. A cell that cannot reach the regime is not a witness. *(After review: the six cells of `scratchpad\dk\out-greview` are such cells for E15: 6 MB, paced, `sout = 0` on the ticks I read.)*
- Seeds: E15 (~~**NOT SHOWN** in the engine sim;~~ *after review: shown, see 6a;* shown red in the model at 1 symbol per batch in Docker: 1 586 releases into an empty count). BBR c2 fill 0.785 (**SHOWN** in `cc_sim`, not in the engine sim).

**7. Law liveness on every battery: runs, moves, not pinned.**
- The pinned-law check reads each new battery when its logs are committed, not four frozen archives. Shares are taken on post-boot ticks. Each clamp prints which bound set the value. A row never run at any seat of any battery carries a NEVER-RUNS verdict. The seat-coverage table becomes a gate for ledger rows on the default path: MISS in every seat fails.
- Catches: rows 4, 5.
- Cost: about 2 days Python; new gauges need engine bytes behind `RWM_DIAG` (after the freeze).
- ~~Seeds: C06 at its 100 ms cap on 80 of 80 block-51 c2 rows and C08 `sampler_bind` 0.98–1.0, both untagged (**SHOWN** post hoc, `C.md` items 5 and 8).~~
- **After review (2026-12-01).** Those seeds are not new: C06 and C08 sat on the owed list since 20 Nov, so the old check already saw them and let them through. New seeds, each a thing the current check cannot see:
  - R07: `wsize = 201` is set by the head-side cap, not by the law's own clip, so a bind gauge on the law's clamp reads the wrong witness (`R.md` line 32). The check must name which bound set the value (**NOT SHOWN** as a check).
  - F01: the whole-run `[SUMCAP] pin=` reads 0.74–0.98 at c8; on late ticks it is 0.97–1.00 (`F.md` line 583). The check must read post-boot ticks (**SHOWN** post hoc in `F.md`).
  - Class rule with its floor: PIN when every row of a cell is at or above 0.5, moving when every row is below, MIXED otherwise (reported).
  - **Artifact CI inspects:** `pinned_summary.json` over every archive on the manifest (`archives_manifest.py`, shared with gate 2).

**8. The merge guard gets absolute clauses and off-Bulk stages.**
- Gate 2's ratios become guard witnesses on both arms, so a defect present in BASE and CAND still fails. Auto and Realtime stages with execution witnesses, as `meas-guard-bulk-blind` already requires.
- Catches: rows 1, 2, 8 on the real stack; any repair-path change.
- Cost: VM time per guard (inside the five-hour cap; n or cells cut by registration).
- Seed: the E15 fix's own guard: the count ratio must be red on BASE and green on CAND at c2 Auto (**NOT SHOWN**).

**9. Registration before data for the sim and the toy too.**
- Rule 11 extends to any sim, `cc_sim` or `tools/toy` result that feeds a decision: cells, seeds, the utility and the prediction are committed first; the results file cites that commit, and a check confirms it is an ancestor and the scorer's hash matches. Seeds are fresh, ~~n ≥ 8,~~ never hashed from the cell (M04). *(After review: seed i of a cell is the first 8 bytes of sha256(registration commit sha, cell id, i). It cannot be picked after the data, and a new registration draws new seeds. The seed count has no floor I can state: today's BBR candidate passed at 8 seeds and failed at 32, so a registration states its n and the smallest effect that n can show, and 8 is only the least for reporting a spread. **Artifact CI inspects:** the results file's `registration: <sha>` line; `tools/ci/registration_check.py` recomputes the seeds.)*
- Catches: row 9; the 8-seed pass that fails at 32.
- Cost: half a day for the check; a commit per result.
- Seed: the stale-backlog first draft, scored on runs already read (**SHOWN**: caught by hand today, three registrations followed).

**10. Mutation runs on the engine's pure laws only.**
- `cargo mutants --file` on `net/recovery_laws.rs`, `net/store_cap.rs`, `control/estimator.rs`, `scheduler/path.rs` and `place.rs`, against `--lib` tests, weekly. Not the whole engine.
- Catches: engine laws no test pins; a deleted charge call.
- Cost: weekly CI hours; triage per function. Start only when gate 5's baseline is classed.
- Seed: the mutant that deletes one `charge_in_flight` call must be caught once gate 6 exists (**NOT SHOWN**).

**11. **After review (2026-12-01).** Estimator memory in round trips** (root-cause row 3 had no gate).
- Each estimator row of the ledger declares its memory (`memory: <n> round trips`, or its window) and names a step-response test. The test drives a step at a stored row's real sample cadence and asserts the time to within 1 % of the new level, in round trips. The reference is computed in the test from the cited source (RFC 6298's two lines at one sample per round trip), never from the proposed form.
- Catches: row 3; any filter whose memory is counted per sample where its readers assume per round trip.
- Cost: about 1 day for the smoothed RTT; one test per estimator after that. Host test, no release bytes. Deterministic, so no noise band.
- **Artifact CI inspects:** the `memory:` field and the named test (gate 3b's check).
- Seed: the smoothed RTT remembers 7.5 samples at 1–80 kHz (**SHOWN** post hoc, `clocks-work` `ewma_anchor` outputs); the test itself is **NOT SHOWN**. It lands red as a defect test of `model-fix-srtt-sample-gain`.

**12. **After review (2026-12-01).** Units and denominators along ledger edges.**
- Each ledger row states the unit and the denominator of every input and of its output: per datagram handed over or per datagram sent, per sample or per round trip, per tick or per second, per path or pooled, at which hint. `ledger_check.py` fails on a `depends_on` edge whose two ends disagree.
- Catches: the class behind rows 1 and 3 and several of the 35 contradictions.
- Cost: about 2 days to fill 87 rows; the filling itself is reviewed (gate 1).
- **Artifact CI inspects:** the `units:` map per row.
- Seeds (**NOT SHOWN** as a check; each is a reviewed finding): F01 reads a handed-over rate as a sent rate (E04); E01 is per sample where readers assume per round trip; R07 multiplies an Auto clock by a Realtime rate; F07 compares slots with milliseconds.

### 3b. Thresholds and their noise floors (after review, 2026-12-01)

| gate | threshold | noise floor |
|---|---|---|
| 2 | fed loss / truth per row in [0.90, 1.10] | 0.99–1.01 on 66 honest leg-rows; 0.95–1.03 quoted for earlier batteries |
| 3c | a list line with no class, node and date fails at 14 days; two red nights in a row fail | ages, not statistics; nightly failed 2 of 11 single nights, never two in a row |
| 4 | the expected message appears in the panic | deterministic |
| 6 | count at least the datagrams on the sim link, per tick; later an upper band and a goodput share of the link | the lower bound is an inequality and needs none (clean paced cell: 2.05, p05 1.77, one seed, 60 ticks). The upper band and the goodput share are **not measured yet** and wait for registered seeds |
| 7 | bind share ≥ 0.5 on post-boot ticks, every row of the cell | row-to-row spread at one cell (F01 c8 late ticks: 0.97–1.00) |
| 8 | gate 2's band; rank-minp p > 0.05 | calibrated on identical runs (§41c) |
| 11 | settle time within 1 %, in round trips | deterministic |

## 4. What not to do

- **No more pins of today's code.** Absolute pins of a function's output assert the model against itself. A new pin needs an anchor from outside (gate 1's checklist).
- **No new allowlist without a burn-down.** Baseline, owed, quarantine and miss-reason lists are where findings went to sleep. Gate 3c is the price of each list.
- **No mutation testing of the whole engine.** The math crate alone gave 1 721 mutants and 486 survivors on 20 CI shards; the engine is far larger and its tests are loopback runs. Mutation measures tests, not the protocol.
- **No bigger VM guard on every change.** One VM, a five-hour cap. Absolute checks belong on stored logs and in the sim first; the guard only confirms.
- **No sixth model.** The wasm model, the toy, `cc_sim`, the stateright model and the engine sim already disagree in places. New truth checks use the engine sim and the VM's `[TRUTH]` line. *(After review: models inside tests count. `xpath_ledger_model` in `net/tests.rs` hid E15 by running at 8 symbols per batch. An in-test model reads its parameters from the engine (a shared constant, or an assert at the send site) and is bounded against the engine sim, or it is deleted once a sim cell covers the same quantity.)*
- **No formal verification of the engine.** The first plan found Kani catches none of these classes.
- **No ledger re-audit by reading.** Reading without recomputing is what today's reviews corrected, in the ledger and in the first drafts. A row is re-read only by a script over stored logs, then reviewed (gate 1).
- **No review of routine work.** ~~Gate 1 is for documents that carry numbers or verdicts and for law changes, not for harness or docs edits.~~ *(After review: decided by a script, not by judgment. A change needs gate 1 when its diff touches a function named in a ledger row's `loc`, the paper, `docs/derivations/`, a status verdict section, a verdict or formula field of the ledger, or a registered scorer in `tools/l1`. Everything else is routine. `tools/ci/needs_review.py` prints the list for a push range; it needs gate 3b's `file::fn` form of `loc`.)*
- **No gate on a threshold without its noise floor.** A gate that flaps gets ignored, as the seat-coverage job was. *(After review: the floors are in section 3b; gate 6's upper band and gate 9's seed count have none yet.)*
- **No blanket coverage target.** Coverage shows a line ran, not that it is right.

## 5. Roadmap lines for the first gates (proposed; I am read-only)

**After review (2026-12-01).** Replaced by `plan-nodes.md` (full node fields, checked on a scratch copy of the roadmap with the repo's `build.py` and `check.py`: `check: OK`). What changed: later findings get their own defect nodes linked by `qualified_by` and done nodes are not extended; gate 2 lists its three seeds; gate 4's done criterion is a fixture; gate 5 is two nodes, classing first, and ends with `find_t_cut` deleted.

- ~~`meas-gate-review-repro` (meas, process): gate 1. Done when the protocol and checklist are in `docs/measurement-discipline.md` and one blind repeat of the E06 seed has run.~~
- ~~`meas-gate-truth-ratios` (meas, no-cargo): gate 2. Done when `truth_check.py` is red on the three seeds and in tier A.~~
- ~~`infra-gate-ledger-residue` (infra, no-cargo): gate 3. Done when the three checks run in the `tools` job and every list line has a class, node and date.~~
- ~~`infra-gate-red-first` (infra): gate 4. Done when the `defects` job fails on the G01 seed and the commit-order check is in tier A.~~
- ~~`infra-gate-mutants-burndown` (infra): gate 5, extends `infra-test-mutation`. Done when `find_t_cut` fails the compare.~~
- ~~Gate 6 extends `infra-test-sim-engine`; gate 7 extends `infra-test-pinned-law-check` and `infra-test-seat-coverage`; gate 8 is `meas-guard-bulk-blind`; gate 10 extends `infra-test-mutation`. Ledger fixes stay on `model-ledger-corrections`.~~
- CLAUDE.md also needs two corrections (owner's file): the ρ deny test has landed (`raptorpath/tests/rho_deny_list.rs`, in CI), and `find_t_cut` has no bounding test and no reader. *(Kept; gate 3b makes both mechanical.)*

## 6. Not verified

- Gate costs are estimates, not measured.
- Why the seat-coverage job turned green on 30 Nov was not traced. I read one of its nine failing logs.
- Whether §48b's c2 goodput failure and today's BBR diagnosis are the same defect.
- Who wrote the ledger and how; only that no second reader is recorded.
- The seeds marked NOT SHOWN.
- Whether the engine sim can fill quinn's send buffer (the E06 mechanism) was not checked.
- The count of 321 struck claims is a count of `~~` pairs in the nine docs; some are wording, not errors.
- I did not re-run the reviewers' scripts; SHOWN cites their stored outputs. *(After review: the plan's reviewer re-ran `plc_rows.py` and `q3.py`; both reproduce.)*
- After review: gate 2's "0.95–1.03 for earlier batteries" is the ledger's quote, not re-read. The 60-day and 14-day limits are proposals. The bare-ignore count is the reviewer's 24; my grep of `raptorpath/src` and `tests` reads 26 lines.
- After review: the two sim probes are mine, post hoc, unregistered, one or two seeds; nobody has re-run them. ~~The zero count every 2 s and~~ The 14 % queue drops in the unpaced cell are an observation, not a diagnosis. *(Corrected: the zero every 2 s was the server's sender in the same log.)*
- After review: the revised text (gates 6a, 11 and 12, the four rules, section 3b) has not been read by the reviewer.
- ~~After review: the depends_on edges of `plan-nodes.md` section 3 move twelve law nodes from `next` to `blocked`. That is what "no law fix merges before the slice" costs on the roadmap; the owner or coordinator may prefer fewer edges.~~ *(After the coordinator's decision: narrowed to one node; no state changes.)*
- After the decision: gate 4's merge rule is text only. The stored guard output has no agreed off-Bulk form until `meas-guard-bulk-blind` lands, so until then the check fails every engine law fix, which is the rule.
