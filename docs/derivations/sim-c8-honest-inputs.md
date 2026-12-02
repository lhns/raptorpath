# sim-c8-honest-inputs: does the c8 fast-leg queue go with honest placement inputs, or does placement's law need changing? (registered simulator experiment, 2026-12-02)

Node: `place-defect-spill-queue`. Background: `store-coupling.md` (the spill queue), ledger K05/K06 (`ledger-wave/K.md`), `inflight-count.md` (E15, branch `inflight-fix` 8082d61a).
Status: §1 (fidelity pass clause; amended once before any row existed: the store knob, the first launch with `RWM_STORE` was stopped during its build) written and committed BEFORE any fidelity row was read; the experiment's registration (§2 on) follows in a later commit, before its first row.

## 1. Fidelity first: the simulator must reproduce the stored c8 static map (pass clause, written before reading any row)

**Instrument.** `raptorpath/tests/sim_full_store.rs` on main (`02cf9213`, built at `02cf9213` itself), default legs (SIM_LEG0 `100,2,6,0.0253,1250000,6.3`, SIM_LEG1 `20,15,10,0.0476,1250000,3.5`), Bulk, reliable, 600 MB, static store W set as the stored arms set it: `RWM_STORE_PATH_POOL` = W/2 (`tools/l1/plan60.py:70`, `loopdiag_battery.sh` P arms), so the dynamic law runs and the pool ceiling 2·pool = W binds over it, as on the VM where the law latched at its ceiling. Not `RWM_STORE`: that switches the dynamic cap off and with it the per-path store gauge `sout=` (`sender_policy.rs:524`, `percap_track`), which this experiment reads, W ∈ {160, 224, 256, 320, 384, 512, 768, 2048}, seeds 42, 7, 11 (n = 3 per W).

**Reference.** The stored T = 0.15 c8 map, `store-coupling/legs.out` (s56 P / s60a G arms) and `coupling.out`: slow-leg share 0.004 / 0.018 / 0.034 / 0.077 / 0.111 / 0.128 / 0.136 at W 160 / 224 / 256 / 320 / 384 / 512 / 768; W₉₅ = 333.6, W₉₈ = 414.1 (goodput over the session's largest static arm).

**Readout** (per row, LATE = t ≥ 15 s, the client sender's ticks only: `[DIAG]` with `cum` > 100 and the `[C8CONV-S]` that follows them, from `-all.log`): slow-leg share λ₁/(λ₀ + λ₁) from `[C8CONV-S] sp=` deltas (as `legs.py`); goodput = 600 MB / virtual completion time; gp/ctl with ctl = the W 2048 median; W₉₅/W₉₈ by linear interpolation of the per-W medians (as `coupling.py`).

**Pass clause** (all must hold):
- (F1) slow-leg share, median over seeds, within ×0.7–1.4 of the stored value at every W with a stored share ≥ 0.01 (W 224, 256, 320, 384, 512, 768);
- (F2) W₉₅ within 15 % of 333.6 (283.6–383.6) and W₉₈ within 15 % of 414.1 (352.0–476.2);
- (F3) the static cap is the one set: `[DIAG] win=…/C` reads C = W on ≥ 95 % of LATE ticks of every row at W ≤ 768 (at W 2048 the sim's own law may sit below the ceiling; reported, and the control is then the law's cap, which the stored map shows is past the goodput plateau from W 768 on).

Reported beside the clause, not part of it (they decide whether the fix arms can act in the simulator at all): per-leg `infl/sout` (stored c8: 0.26–0.30) and the share of LATE ticks with the per-path window `scw=` at MAX_CWND = 10 000 (stored pinned rows: 0.75–0.90); the fast leg's echo loop s₀ against its 16 ms top.

**If F1–F3 fail, the experiment stops here and the gap is reported.**
