# VM measurement: main's sender CPU before and after the CPU merge (reported only)

Question (roadmap: "sender CPU work merged; CPU saving not shown"): did main's client and server CPU per GB move between `8ecfdc67` (before the CPU merge `29fc5055`) and `c35ba0db` (after it), at diagnostics off, at Bulk, Auto and Realtime c2? Reported only: no label, no merge decision, no candidate. The session settles whether the saving is real, absent or below the noise the VM allows.
Status: DRAFT until the tag `cpu-meas-frozen`; no VM contact before it.

## 1. Seats and arms

| seat | build | arm |
|---|---|---|
| BASE (PRE) | main `8ecfdc6710eb4143c5cac1c61e4145e395567268` (packing from the dial merged; before the CPU merge) | B |
| CAND (POST) | main `c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3` (after the merge `29fc5055`) | C |

- Engine diff: 21 files, +601 -116 (`git diff 8ecfdc67 c35ba0db -- raptorpath`): the sender CPU work and the default-off switches' code. The release binary differs by design; the arms differ by the binary alone.
- Both seats are built on the VM in fresh target dirs by the rehearsal (`LD_PLAN=offbulk-1 LD_REHEARSE=1`, pins `LD_PIN_BASE` / `LD_PIN_CAND`); their shas are recorded in `BINSHA.txt`.
- Env on every row: the shipped default machine, diagnostics off (the battery's own `LD_DIAGS=off` token: no `RWM_DIAG`, `RWM_RDIAG`, `RWM_RTOBS`), no `RWM_*` switch. The arms are interleaved: every group runs both arms once per cell, the arm order and the binary slot of each group drawn from `ORDER_SEED` 7501 (the guard's randomised order), the netem seed shared by the group's arms.

## 2. Stages (c2-100, rho = 1; n = 36 per arm and cell)

| stage | hint, size | row price (s) | rows | seconds |
|---|---|---|---|---|
| DB | Bulk, 600 MB, timeout 200 s | 80 | 72 | 5 760 |
| D | Auto, 600 MB, timeout 200 s | 80 | 72 | 5 760 |
| DR | Realtime, `--window-reliable`, 100 MB, timeout 150 s | 30 | 72 | 2 160 |
| | installs 260; replacements 3 x 600 | | | 2 060 |
| **session, worst case** | | | 216 | **15 740 (4.37 h)**; `LD_HARD` launch + 4.75 h (17 100 s) |

The row prices are the registered ones (`reg-stack-promotion` §6); measured wall times run lower (Auto 53-61 s, Realtime 14-16 s per row), so the typical session is about 3.2 h. The rehearsal: the plan's own minimum, the two builds (about 15 min) and the tools tests (about 55 min); `LD_HARD` launch + 12 600 s. One session, under the 5 h cap.

## 3. Readings and the noise bound

Per stage and per clause (`cpu_cli/GB`, `cpu_srv/GB`) `cpu_main.py` prints:
- `r` = median of C rows / median of B rows (POST over PRE; below 1 is a saving);
- `q` = B's half-split resolution: the 95th percentile of the relative difference of the half-per-seed medians of B's own rows (`s69c_report.q95_halfsplits`, the stage-D rule of `reg-bbrrs-alone.md` §6);
- the paired view: the median of the per-group ratios C/B (groups share a netem seed), with the exact sign-test p and a 95 % interval from the order statistics;
- the label **RESOLVED-DOWN** / **RESOLVED-UP** iff |r - 1| > q, else **UNRESOLVED(q)**. Goodput and (diagnostics are off) no other readings; goodput C/B is printed beside.

### The n calculation

q95 of half-split differences scales as 1/sqrt(n): q(n) = q(12) x sqrt(12 / n). Target q <= 0.03.
- **cpu-frozen-a1 stage D** (A c2, diagnostics off, n = 12 per arm, `guard-host.txt`): q = 0.1691 (client), 0.1792 (server). To reach 0.03: n = 12 x (0.1691 / 0.03)^2 = **381** (client), **428** (server) rows per arm; at Auto's 80 s that is 2 x 428 x 80 = 68 480 s (19 h): **impossible in 5 h**.
- **A quiet session** (the in-flight guard's B rows, diagnostics on, same cell, n = 12): q = 0.081 / 0.095 at Auto (n = 88 / 120 for 0.03), 0.047 / 0.029 at Realtime (n = 29 / 11), 0.021 / 0.013 at the paced cell. Even there Auto needs n = 88-120 per arm.
- **What 5 h fits:** the budget above (worst case 15 740 s) holds n = 36 per arm and cell at all three cells. Expected q at n = 36: Auto and Bulk 0.098 / 0.103 at the stage-D spread, 0.047 / 0.055 at the quiet spread; Realtime 0.027 / 0.017 at the quiet spread (0.31 at the CPU session's Realtime spread, which was far noisier). So **q <= 0.03 is expected only at Realtime and only in a quiet session**; at Auto and Bulk the bound that fits in 5 h is **q about 0.05-0.10**, and a saving smaller than that reads UNRESOLVED.
- The alternative within 5 h is Auto alone at n = 90 per arm (2 x 90 x 80 = 14 400 s): q about 0.03 (quiet) to 0.06 (stage-D spread), no Bulk or Realtime. This registration takes the breadth the brief asked for.

No effect is predicted (reported only). The merge's own claim (`reg-cleanup-cpu.md`): `cpu_cli/GB` K/B <= 1.00, `cpu_srv/GB` in [0.97, 1.03].

## 4. Budget and launch

`plan_offbulk.py budget-token offbulk-1` reads 15 740 s and `hard-offset` 17 100 s for this registration. Launch (VM worker): the rehearsal as `reg-inflight-main.md` §Launch with `LD_OB_REG` = this document, then the session with `LD_RUN_OBR`, the pins, `LD_BIN_PREBUILT_{BASE,CAND}` from the rehearsal's `binsob` and its shas, `LD_PRIOR_TOOLS` = the rehearsal run. No `RWM_*` env. Host: `cpu_main.py` over the three stage ledgers.

## 5. Registration block (form §9.1)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: cpu-main-measurement; fixes: none; ledger rows: none; default-off arm: no
- BASE: main 8ecfdc6710eb4143c5cac1c61e4145e395567268; CAND: c35ba0dbb38d7f9c0ebf4ba0d509be0e4514afe3; engine tree: (at the rehearsal)
- Changed law: none (a CPU measurement of main before and after the sender CPU merge)
- Law gauge: token none (identity); "ran" condition present on each arm; direction CAND vs BASE none; BASE reading if the law is new none
- Bounds in the closure: none
- Stages: registration stages D (CPU Auto, C v B), DB (CPU Bulk, C v B), DR (CPU Realtime, C v B)
- Stage groups: D 36, DB 36, DR 36
- Headroom (rule 16): not claimed (reported only)
- Trade clauses: none
- Decision readouts: none
- Absolute clauses: none
- Predictions: section 3
- Sessions: 1 = DB, D, DR (replacements 3, hard 4.75)
- Seat strings: none
- Seeds 42, 7; 36 per arm and cell; exact null
- null: exact
- order: randomised 7501
