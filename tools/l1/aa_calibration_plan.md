# A/A calibration session (S against S): plan, not launched

Question: how often does the windowed fed-vs-truth clause (offbulk_windows.py, family `window_cell`) fail a build that has no defect? Its thresholds (0.90 share, 0.75 severe, allowance ceil(n/12), 5 qualifying windows, 0.5 coverage, 2 % dilution) are provisional until this is read.

## What runs
- Seats: BASE, MID and CAND are all the S build 2f473d83 (the lossfeed build), installed by sha; every seat prints the lfe/lfl and ldm tokens. LD_OB_AA=1 aborts (ABORT-BUILD) unless all seat shas are equal.
- Registration: the batch-1 text with `Variant: identity` (expected verdict IDENTICAL; a `law` variant would read GUARD-BLIND because no gauge moves between identical arms).
- Session: offbulk-2 only, `LD_OB_AA=1 LD_OB_AA_STAGES=A`. No G, no GZ, no R/P/M.
- Rows: stage A is 12 groups x 2 cells x 3 arms = 72 rows. At A c8-100 that is 36 S-build rows, each sampled by wire_sample.sh (all arms, so the sampler load is identical). One row below 0.90 is 1/36, about 2.8 %: that is the resolution of the false-fail rate.
- Time: session worst case 8 420 s (2.3 h, LD_HARD at +4.5 h) plus the rehearsal's 4 500 s: about 3.6 h, under 5 h.

## What is recorded
- The record is the session's `--partial` file: `GUARD-PARTIAL`, `GUARD-VERDICT-PARTIAL IDENTICAL`, `GUARD-AA seats=equal expect=IDENTICAL`, `GUARD-CALIB` per arm and `GUARD-CALIB-ROW` per row (share, share under wrtt, qualifying/total windows, diluted windows, lag used, rtt, wrtt, measured sampler period, UNREAD reason).
- Every row's `<row>-c.log` and `<row>-wire.txt` is pulled, so the thresholds can be re-read offline without another VM session.
- The sampler cadence line of `bash tools/l1/test_wire_sample.sh` on Linux ("samples in 4.5 s at 0.1 s") is kept with the plan; the per-row `period_s` in GUARD-CALIB-ROW is the measured one on the VM.

## What is read from it
1. False-fail rate of the quantifier: rows below 0.90 (an UNREAD row counts as below) over 36, and the confirmation path's rate (HOLD cases that clear).
2. rtt vs wrtt: share vs share_wrtt per row; the lag that gives the tighter distribution is the one the clause keeps.
3. Dilution and coverage: how many windows are diluted (> 2 %) or fail to qualify at c8, and whether 5 qualifying windows and 0.5 coverage are reachable on real rows.
4. Sampler period and alignment: the measured period, and whether the TICK offset leaves any row UNREAD.

## GUARD-BASE-WITNESS witness=IN-BAND on B
The base witness is B's row-average fed/truth at A c8 leg 0, expected OUT of band (stored 1.20-3.22). In an A/A every arm is S, so B reads in band by construction: IN-BAND there is expected and is not a failure of the A/A. In a real batch session (B = main) a B median inside [0.90, 1.10] means the defect the loss-feed member fixes is not visible on this row set, so the windowed clause cannot discriminate there. That must read UNSCOREABLE for T-window (not a PASS of the clause): the witness has failed. This is stated here; it is not yet enforced in the scorer (the line is printed, report-only), and enforcing it is the next change once the A/A has shown B's real distribution.
