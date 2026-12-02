# Pending owner decisions (kept current; last updated 2026-12-02)

Only calls that need the owner by project rule (accepted ADR or CLAUDE.md text, or explicitly owner-reserved). Each has a recommendation and what happens by default.

1. **ADR-0084's fate.** You said "then that whole adr is shit" (22 Nov). Its build nodes are frozen; six roadmap items depend on parked ADR-0084 nodes (cc-pacing-audit, model-skip-rule-efficiency, rec-adr84-guard, model-toy-stage2-plan, model-ordering-hold, meas-disorder-price). Recommendation: supersede ADR-0084 by the three-knob model once its proof is green; until then the six stay parked.
2. **S06 CPU over its flag** (+15.6 % / +20.9 % against 8 / 12 %). Fable: keep S06 as the default. Needs your confirmation because the flag was a registered threshold.
3. **Three held branches** (since 27 Nov): the Copa/BBR fusion ADR amendment (adr68-amend), the metrics design (otel-design), the paper reconciliation (paper-recon).
4. ~~CLAUDE.md line for the engine rho deny test~~ — done (owner: "do these", 2026-12-02).
5. **Hand-off gate F1:** after "i want bbr fixed" (2026-12-02) it is BUILT default-off on branch `gate-cpu` (paper §6.8 Variant F1 first; arms on the producer's last look, not on a refusal). Making it the default stays yours.
6. **Paper §8.4 amendment** (the gate reads cwnd): moved from "before step 2" to "before any merge" (reg-handoff-gate §17.1).
7. **Plan 69's outcome** (pending): predicted FAIL through CPU; if so, the question is a CPU-for-delay trade (c2 in-order delay 344 -> ~41 ms for about +7-11 % CPU). **Our BBR alone** reaches main default-off with the G2 merge; whether it becomes the default is decided on its own scored guard (registered 17.5, next VM session after plan 69), with the collapse check on the same binary.
8. **Your Windows user name in committed files.**
   - On main: `docs/derivations/f2-framing-design.md:692` (the host cargo lock path) and `tools/build_paper.sh:27` (the local pandoc path; line 131 carries your name as paper author, presumably intended).
   - In branch history: `docs/l1-raw/bbrrs-r2/red.txt` (scrubbed on gate-step2, still in older commits). The old 68u result tar was purged from the branch, but GitHub may keep the object by id.
   - Want them replaced with placeholders? Only GitHub support can purge old objects.
10. **From the derivations batch (docs on main, `docs/derivations/`):**
    - **Repair/resend split (ADR-0050):** half wired; resends run 0.97 per hole at c2 Auto although 85 % of holes close by decode (about 1.7 % goodput). Recommended B, a superseding ADR (Proposed draft in `adr50-split-choice.md`): resend a hole only while its missing degrees of freedom exceed the live repairs covering it.
    - **Per-path loss timer at every ρ (R2):** touches an ADR-0084 site; frozen with ADR-0084.
    - **Repair debt rule S** (no ack credit; `repair-debt-accounting.md`): if ADR-0037 is accepted, S supersedes its ack-advance subtraction.
    - **Realtime's in-order delay regression** under the continuous hint laws (c2 about 187 -> 390 ms, c8 about 1.7 -> 5.5-6.4 s), the duplicate send's deletion, the symbol size: asked after plan 69b, which reads Realtime delay with and without the gate.
11. **Three knobs:** in a drain after a long outage the builds lose to the old design under a mean-type score and win under the paper's p95 score (receivers matched, fresh seeds); the wait law prices a backlog only under overload. Requirement 1 (nothing dropped at T = infinity) has no verbatim owner quote: kept binding; say if it is not yours. Fix being derived (one law across the overload edge). Also: R8's trade (ties from delta 0.022 sustained, loses share on overloads ending at 6-10 s) and the band below 0.022 (negative-result run pending).

## Added 2026-12-02
12. **Plan 69c1 stage D trigger: UNRESOLVED** (reg-bbrrs-alone §6, §14). With diagnostics off, the switched-off build's CPU reads Z/B 0.985 client / 0.951 server, but this session's resolution is 4.7 % / 10.4 %, so a cost up to about that size is not excluded. Default: no action; a later guard with more rows prices it.
13. **Routing of our BBR's c8 failure** (reg-bbrrs-alone §15). The cause is diagnosed from stored rows, not confirmed by a registered run (§9.1; the store-cap sweep is owed under `rec-defect-full-store-holes`). The trigger is the controller (it keeps the fast leg's queue short); the amplifier is the engine (full sender store, 64-range SACK cap, slow hole repair), which main suffers too (4.8 s in-order delay). §9.5 does not decide this: its route is conditional on the send-buffer cause, which the rows do not support. No bbr_rs fix round follows on the delay by §9.4 (the oracle has no in-order delay and no c8 cell). Recommended: treat it as an engine defect (`rec-defect-full-store-holes`, being reproduced in the simulator), not a bbr_rs defect; turning the gate on with bbr_rs is a recommendation, not a registered route.
14. **Queue policy when quinn's send buffer is full** (`loss-feed-local-drops.md`): never-evict, a buffer bound, or rely on the gate. Separate from the loss-feed fix, which works under any of them. Default: today's drop-oldest.
15. **Loss-feed fix default-path cost** (8 bytes per staged datagram, one quinn stats read per send while evicting): accepted by the coordinator for build; the guard's CPU clauses price it before merge.
