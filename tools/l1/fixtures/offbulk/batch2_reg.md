# batch 2 registration block (revision 2, section 12 verbatim): the parse fixture of test_offbulk_b2.py

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: law; change: batch-2 (batch2-stack2, switches on in S-1 and S); fixes: model-fix-inflight-count, bbr-gate-cleanup, sender-fixes, recv-cleanup (refactors only); ledger rows: E15; default-off arm: no
- BASE: rejoin-fix3 b45bf970ed0c02b06e2d93d60ad66ae0741b4c02 (main after the rejoin merge; pinned at the merge); KCPU: 1b64848c747e36ba8e0204219d9379d2b0684aba (b2s2-segB: segment B prime); STACK-1: cebdd6adf60732c84b32b59c6cbf9f0789965bfb (b2s2-mid: B prime plus the gauges); CAND: (the engine tip at the rehearsal; b2s2-engine 202f0d38 today); engine tree: (at the rehearsal)
- Arm env: P RWM_BBRRS_IDLE_RESTART=1 RWM_BBRRS_PROBERTT_NOFULL=1 RWM_HOFF_QWIN_AFTER=1 RWM_FATE_SPAN=1 RWM_TAPER_CADENCE=1 | C RWM_BBRRS_IDLE_RESTART=1 RWM_BBRRS_PROBERTT_NOFULL=1 RWM_HOFF_QWIN_AFTER=1 RWM_FATE_SPAN=1 RWM_TAPER_CADENCE=1 | B0 RWM_RATE_TSEND=0 on BASE | K none on KCPU
- Changed law: scheduler/path.rs::PathState::charge_in_flight via net/mod.rs::BatchCounter::next_charged (paper 5.7)
- Batch members: idle-restart: token qidr= ran > 0 cells A/c2-100, R/c2-100, P/c2-100, E/c2-100 | probertt-nofull: token qnfs= ran > 0 cells A/c2-100, M/c2-100 | qwin-after: token qwa= field 1 ran > 0 cells A/c2-100, R/c2-100, M/c2-100, P/c2-100 | fate-span: token fsp= field 1 ran > 0 cells A/c2-100, R/c2-100, M/c2-100 | taper-cadence: token tpc= field 1 ran > 0 cells R/c2-100, E/c2-100 | inflight-fix: token infl= ran > 0 direction up fixes T-count (section 5.3)
- Bounds in the closure: release-floor=rwz, sweep-horizon-floor=swp
- Stages: core A, R, P, M; extensions E, C; C cells c2-100, c8-100; registration stages D (CPU, K v B, A c2 cell, diagnostics off), TF (frames, B v B0), TH (headroom, B v B0); B0 at A c2-100 and E
- Headroom (rule 16): section 8 of batch 1 (A c2 24 %, A c8 26 %, R c2 31 %; M read in session; P, L paced), to be re-read on B's session-1 rows (the default moved)
- Trade clauses: none
- Decision readouts: per member (section 5.3)
- Absolute clauses: held cells at this date A/c8-100 (E06); fixes an owed input? T-count and IFD-ID (E15)
- Predictions: sections 3, 5.3, 6
- Budget: sessions R, 1, 2, 3 as section 8
- Sessions: 1 = G, A, R (replacements 4, hard 4.25); 2 = P, M, E (replacements 3, hard 3.5); 3 = C, D, TF, TH (replacements 4, hard 3.75)
- Seat strings: BASE need tsend=x forbid ifd=,reorder_refused=,RWM_FATE_SPAN | KCPU need RWM_FATE_SPAN forbid qidr=,ifd=,reorder_refused= | MID need qidr= forbid ifd=,reorder_refused= | CAND need ifd=,qidr= forbid reorder_refused=
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; exact null
- null: exact
- order: randomised 7212
