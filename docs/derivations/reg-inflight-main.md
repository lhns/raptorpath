# VM guard: the in-flight count fix on main (registration FROZEN, 2026-12-08)

One change per session (CLAUDE.md, 2026-12-08). Form: `guard-offbulk.md` (offbulk-v2), law variant, one candidate. Node `model-fix-inflight-count` (ledger E15). Plan and order: `vm-guards-after-flip.md`. Carried over from batch 1 (`batch1-vm-guard-registration.md` on `batch1-reg`) and batch 2 (`batch2-registration.md`): the law, IFD-ID, the rule-18 verdicts on the release floor and the sweep horizon, and the host screens.

**Status: FROZEN (2026-12-08), after review `rvb2` and its fixes.** No VM contact before this commit. Any change from here is an amendment committed before the session.

## 0. Short answer

- **Arms.** B = main; C = `vm-inflight` (main plus the fix). Only C against B; 12 + 12 per cell, seeds 42 and 7, exact null, order `randomised 7313`.
- **What it should move, and is scored on:** its gauge `infl=` (up, ACTS at A c2 and M c2), IFD-ID (exact on every C tick), and, at N = 2 (A c8), no harm by the bands of §4. At N = 1 no reader of the count acts on the new default (the screen's `atcwnd` = 0; the repair cap reads the gate's spare), so the c2 outcome clauses are predicted unmoved and are the family's no-regression check.
- **Stages.** E15's closure: core A (c2, c8), R, P, M; extensions E (ρ < 1, reported without R2) and C (preset continuity, c2 and c8, C only); G (41d, Bulk). Two sessions: 1 = G, A, R, P, M; 2 = E, C.
- **Budget:** session 1 worst **14 470 s (4.0 h)**, `LD_HARD` launch + 4.5 h; session 2 worst **8 780 s (2.4 h)**, launch + 3 h; rehearsal 9 340 s. All under 5 h.

## 1. Seats and pins

| seat | build | arm |
|---|---|---|
| BASE | main `e0c585c7` (engine = `accbe909`) | B |
| CAND | branch `inflight` (`bb2c342d`, 25 commits on main `e0c585c7`) | C |

- Release binary: changed by design (`binid: expected-change` lines on the fix's commits).
- Seat strings: CAND must print `ifd=`, `rwz=`, `swp=`; BASE must not. Both print `infl=`.
- Env on every row: `RWM_GEN=0 RWM_DIAG=1 RWM_RTOBS=1 RWM_RDIAG=1`; the shipped default machine (`bbr_rs` and the gate, no pin); every default-off arm scrubbed.

## 2. The change and its readers on the new default

`I_i = n_i − E_i − T_i` (paper §5.7): every per-path sequence charged at `BatchCounter::next_charged`; the leak guard deleted. Readers of the count: `PathState::available()` (the path filter of every pick, cwnd minus the count), placement's load term `I/W` (N ≥ 2), K04's `spare_capacity()` (bypassed while the gate is on: the repair cap reads the gate's spare), and gauges.

## 3. Screen on main (host, registered as `batch2-registration.md` §5.2, re-run on this base)

Builds: K = main with `vm-inflight`'s `sim_truth.rs` (`012632be`), C = `vm-inflight` (`7317bbee`); seeds as registered.

| # | result | verdict |
|---|---|---|
| I1 | all seven asserted tests pass on C (the count covers the link at Bulk, Auto and N = 2; IFD-ID exact at Bulk, Auto and N = 2) | holds |
| I2 | 1.3 % loss, seeds 42 / 43 / 44: C Auto 1.034 / 1.038 / 1.051, Bulk 1.000 / 1.000 / 1.000; K Auto 0.123 / 0.133 / 0.136, Bulk 0.105 / 0.117 / 0.105 | holds |
| I3 | `atcwnd` 0.000 on all 6 seeds, both builds | fails: no reader of the count acts at Realtime N = 1 |
| I4 | `ack_mbit` C/K = 1.000 on all 6 seeds | holds |
| I5 | `inorder_p50` C/K: 0.977 (seed 1), 1.043 (seed 6), 1.000 on 4 (median 1.000) | holds |
| R1 | coded share identical at every `[SOUT]` cell; infl/sout on C rises with loss (Auto 5 %: 1.117-1.131; 10 %: 1.217-1.259) | reported |

The fix makes the count honest at no cost; on main as on the stack, no reader acts at N = 1, so its outcome effect is at N = 2 (§4).

## 4. Gauge, clauses, predictions

| reading | cells | prediction | decides |
|---|---|---|---|
| `infl=` post-boot median, C against B, one-sided up (ACTS at p ≤ 0.05/k, k = 2) | A c2, M c2 | up, about 10× (screen: infl/sout 0.12 → 1.04 at Auto) | ACTS; without it `GUARD-BLIND` |
| IFD-ID: `infl_i − ifd_i = m_rwz,i − m_swp,i` on every post-boot C tick and path | the family cells A, R, P, M (the scorer does not read it at E or C) | exact | the scorer prints `DEFECT-DIAGNOSE` on one violating tick, precedence 1, no confirmation run |
| T-count (`infl/sout` on flat-outstanding ticks) | A c2, M c2 | C about 1.0-1.1 at the c2 leg's loss; B about 0.1 | reported, not banded (it reads above 1.10 once loss passes a few percent, by design) |
| family (form §3.2: A c2, R, M goodput, both CPUs, delay; P wire overhead; A c8 a veto if held, else scored, below) | | no regression (N = 1: no acting reader) | the family p, one-sided, as the form |
| decision readouts (coded share, delay; two-sided at 0.05/k, k = the scored cells: 4 when A c8 reads held, 5 when it is scored) | A c2, R, P, M: none; **A c8: coded share down, delay none** | as listed | `HOLD-UNPREDICTED` on a move in an unpredicted direction |
| **A c8 no-harm bands**, C/B medians | A c8 | goodput ≥ 0.97; coded share ≤ 1.10; in-order delay ≤ 1.25; `cpu_cli/GB` ≤ 1.05; per-leg sent shares reported | outside: `M6-HARM-<clause>`, a hold for the owner (reported bands, not family clauses) |
| E (ρ < 1): delivered fraction, CPU per delivered GB, T-complete | E | unmoved | T-complete absolute; the rest reported (no R2: `[ACCT]` is a test-seams print) |
| C (preset continuity) | c2, c8 | no step above d80 at any preset | as the form |

- **Rule 18, re-derived on gate-on rows** (batch 1's proxy read pre-flip rows with A c2 `rtt` 246-250 ms; with the gate on, plan 69b's G arm reads A c2 `rtt` 26-40 ms, `docs/l1-raw/hoff69/69b/a/diag-ld.tgz`, review `rvb2`): `4 × srtt` is below the 250 ms floor at A c2, M c2 and P, so the sweep horizon is the constant floor on every sweep there (class PIN for the horizon). The scorer classes a cell PIN for the in-flight gauge only when swept mass is non-zero (`swp_finding`: swept ≥ 0.5 × released; released is about 0 after the fix). **Predicted: swept mass 0 on every row**, because a slot is swept only after 250 ms without a release and the stored gate-on rows show a longest release gap of 101 ms (24 rows, A and P, both arms). **What one swept slot does:** it turns that cell PIN (no ACTS there); if both A c2 and M c2 see a swept slot, the guard reads `GUARD-BLIND`. That reading is a release stall of 250 ms or more, reported to the owner as a finding, not a refutation of the fix. The release floor's bind fraction: ≤ 0.01.
- **A c8 is held only if the rows say so.** `offbulk_guard` takes a cell's role from the rows (`truth_check.classify`): A c8 is a held veto only if an arm reads its loss feed out of band or `UNREAD-LOWCOUNT`; otherwise it is scored like A c2. The one stored gate-on reading (69b G) is 0.99-1.01, so A c8 may be scored. Its decision readouts are therefore registered: coded share down (host N = 2: Auto 0.0553 → 0.0539), in-order delay none.
- **The no-harm bands stay reported** and the trade clauses stay "none": a band inside its limit does not rescue a confirmed family FAIL. The family (one-sided, at the form's confirmation) still refutes the change on any clause, A c8 included when it is scored.
- **Host N = 2 reading** (c8-like two legs, 50 rows per hint, `batch2-registration.md` §5.3): completion time C/B median 1.002 (Bulk), 1.004 (Auto), range 0.984-1.026; Auto coded share 0.0553 → 0.0539.

## 5. Stages and cells (form §2; n and row lengths unchanged)

| stage | cell | arms | n | session |
|---|---|---|---|---|
| G | plan 41d (Bulk: c1s-400, c1d-400, c2-100, c8-100) | B, C | 12 per cell | 1 |
| A | c2-100, c8-100, Auto, ρ = 1, 600 MB, timeout 200 s | B, C | 12 | 1 |
| R | c2-100, Realtime, ρ = 1, 100 MB, timeout 150 s | B, C | 12 | 1 |
| P | c2-100, Auto, paced 70 Mbit/s, ρ = 1 | B, C | 12 | 1 |
| M | c2-100, `RWM_DELTA=0.05`, ρ = 1, 600 MB | B, C | 12 | 1 |
| E | c2-100, Realtime, evicting, paced 35 Mbit/s, 262.5 MB | B, C | 12 | 2 |
| C | §51 T1 on C: Bulk, Auto, Realtime presets, P/1.02 v P·1.02, c2-100 and c8-100 | C | 6 v 6 | 2 |

## 6. Budget (form §7 row times)

| session | content | worst (s) | `LD_HARD` |
|---|---|---|---|
| R | builds' pins, one smoke row per (stage, arm), seat strings, tools tests | 5 400 + 3 940 | launch + 2.75 h |
| 1 | installs 260; G 2 930; A 48 × 80 = 3 840; R 24 × 30 = 720; P 24 × 75 = 1 800; M 24 × 80 = 1 920; replacements 5 × 600 | **14 470 (4.0 h)** | launch + 4.5 h |
| 2 | installs 260; E 24 × 65 = 1 560; C 72 × 80 = 5 760; replacements 2 × 600 | **8 780 (2.4 h)** | launch + 3 h |
| (3) | confirmation of the argmin pool if `HOLD-CONFIRM` | about 2 200 | own |

## 7. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: vm-inflight (model-fix-inflight-count); fixes: model-fix-inflight-count; ledger rows: E15; default-off arm: no
- BASE: main e0c585c7cd841c7caa562d14ab5b4a3e5f62df4d; CAND: bb2c342d1953b0459b103fcd304d95472c2b170c; engine tree: (at the rehearsal)
- Changed law: scheduler/path.rs::PathState::charge_in_flight via net/mod.rs::BatchCounter::next_charged (paper 5.7)
- Law gauge: token infl= ran > 0 direction up; ACTS cells A/c2-100, M/c2-100
- Bounds in the closure: release-floor=rwz, sweep-horizon-floor=swp
- Stages: core A, R, P, M; extensions E, C; C cells c2-100, c8-100
- Headroom (rule 16): batch 1 section 8 (A c2 24 %, A c8 26 %, R c2 31 %); re-read on session 1's B rows (the default moved)
- Trade clauses: none
- Decision readouts: A/c2-100 coded_share=none inorder_delay=none; A/c8-100 coded_share=down inorder_delay=none; R/c2-100 coded_share=none inorder_delay=none; P/c2-100 coded_share=none inorder_delay=none; M/c2-100 coded_share=none inorder_delay=none
- Absolute clauses: held cells at this date A/c8-100 (E06) if its rows read out of band (else scored); fixes an owed input? IFD-ID (E15)
- No-harm bands: A/c8-100 goodput>=0.97 coded_share<=1.10 inorder_delay<=1.25 cpu_cli/GB<=1.05 (C/B, reported)
- Predictions: section 4
- Sessions: 1 = G, A, R, P, M (replacements 5, hard 4.5); 2 = E, C (replacements 2, hard 3)
- Seat strings: BASE need infl= forbid ifd=,rwz=,swp= | CAND need infl=,ifd=,rwz=,swp=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7313

## 8. Known limits

- The fix moves no outcome at N = 1 on the new default; the session can show the count honest and harmless, not an outcome gain.
- A c8 is a veto only if its rows read held; its bands are reported, not family clauses.
- `RWM_CHARGE_RECOVERY`: the fix retires the switch, so `lib.sh`'s forward list drops it (the gates test pins the forward list against what the engine reads); BASE still reads it, and `scrub_env.txt` keeps `name RWM_CHARGE_RECOVERY`, so no row inherits it.
- E without R2 (no `[ACCT]` on release builds).

## 9. Owed before the registration commit

1. Owner: accept the A c8 bands (or set others).
2. Pins: done (BASE and CAND above). The harness's single-candidate bands path is on main.
