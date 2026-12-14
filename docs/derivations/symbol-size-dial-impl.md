# Implementation brief: the symbol size from the dial (rate-hint-symbol-size)

Status: **ready, held for an owner decision.** Derivation: paper §5.10, "The symbol size is not a delay dial".
Screen: `reg-symbol-size-screen.md`.

## 0. What the derivation decided

There is no δ-dependent size. Maximising U = ln g − δ·ln d over s gives the upper resource bound at every δ:

```text
   s  =  SYMBOL_SIZE  =  1200 B      at every δ, ρ and N
```

At equal offered load, s moves in-order delay by ±1 ms with no consistent sign. The VM's Realtime delay cost of
1200 B is the link-saturation queue, which belongs to the Realtime rate/queue law (`rate-hint-queue-target`). So
the code to ship is the constant. It already exists: branch `github/hint-symbol-size`, engine commit `d3a2db08`,
with its test commits up to `987c4020`.

**Owner gate (do not start before it):** the owner decides whether this lands now, accepting the measured Realtime
delay (U@50 WORSE, rail broken, until the queue law is fixed), or after `rate-hint-queue-target`. If it waits, the
Realtime VM guard for this change runs on top of the queue-target merge, not on today's main.

## 1. The change (rebase `hint-symbol-size` onto main; do not rewrite it)

- `raptorpath/src/net/mod.rs`: `symbol_size_for_hint(hint)` becomes `const SYMBOL_SIZE: u16 = 1200`, and its one
  call site (`let symbol_size = ...`, about line 605) reads the constant. The doc comment cites paper §5.10 and
  the bound (`min_mtu` 1350 less the per-datagram overhead; TUN MTU = s − 4 = 1196).
- `raptorpath/src/perf.rs`: `chunk_payload_len` takes no hint; it is `SYMBOL_SIZE − 4 − HDR_LEN`. Its asserts
  (about lines 707–712) collapse to one.
- `raptorpath/tests/sim_support/mod.rs::paced_client`: `plen` reads the one size; no `hint == "realtime"`.
- Commit line `binid: expected-change one symbol size at every δ` (the release binary changes, ADR-0082).
- No env switch and no off path. The `RWM_SYMBOL_SIZE_PROTO` seam on `symbol-size-screen-proto` is a screen
  prototype: do not carry it.

## 2. Tests (each must fail on main and pass on the branch, except identity)

1. **Absolute values:** the size at δ = 0.005, 0.5, 5, 50 and at ρ < 1 is exactly 1200. Replace
   `net/tests.rs` (about line 6840, the three `symbol_size_for_hint` asserts) with asserts on `SYMBOL_SIZE` and on
   the size the resolved config of each named hint actually uses: assert the wiring, not just the constant.
2. **±2 % continuity:** at each named δ, the size at δ·0.98 and δ·1.02 equals the size at δ (exact equality;
   the law is constant). Run it through the same resolve path as test 1, with `RWM_DELTA` set.
3. **Deny-list decrement:** delete the four `rate-hint-symbol-size` rows of `raptorpath/tests/hint_deny_list.rs`
   (the `c`/`v` pairs for `net/mod.rs::symbol_size_for_hint` and `perf.rs::chunk_payload_len`, about lines
   109–113) and lower `DEBT_COUNT_MAX` (or `ALLOWED_COUNT_MAX`, whichever counts those rows) by the same number, so the gate fails if a hint read comes back there.
4. **Identity at Bulk and Auto:** `sim_preset_identity` passes with the 20 Bulk and Auto cells byte-identical to
   main. The 10 Realtime cells are expected to differ; list them in the commit message.
5. **Mixed peers:** `f2_mixed_symbol_size` and `f2_undeliverable_counter` as adjusted on the branch. A 512 B peer
   still decodes through the per-path size check (`f2_peer_symbol_size`).
6. The sim tests the branch adjusted for symbol counts (`sim_resend_rules`, `sim_d_frozen`, `sim_lost_tail*`,
   `sim_shed_reach`, `sim_cross_os`, `sim_truth`) stay green. Keep the branch's final state of
   `sim_resend_rules`: `684b2fe3` reverted `0b675c65`.

## 3. Tools that mis-size Realtime rows (fix in the same branch)

494 B mirrors read C's Realtime rows 2.39× wrong: `tools/l1/plan68.py`, `plan51e.py`, `plan51.py`
(`SYMBOL_PAYLOAD["realtime"]`), `offbulk_b2.py` (`E_SYMBOL_BYTES`), `plan_offbulk.py` (`TF_FRAME_B`) and
`raptorpath/tests/sim_truth.rs` (`508.0`). Each reads the row's echoed `symbol_size=` (the start-up witness line)
or the one constant. Then run `tools/l1` tests.

## 4. Docs and done criteria

- Paper §5.10 already carries the derivation. Delete `hint-symbol-size`'s earlier §5.10 paragraph, which this
  one supersedes. Keep its `f2_peer_symbol_size` sentence.
- Law ledger: the S11 row (branch `law-ledger.md` / `.yaml`), verdict "constant by derivation (U monotone in s at
  equal load), no clamp".
- Roadmap: `rate-hint-symbol-size` gets state, outcome and a plain sentence; run `tools/roadmap/build.py` and
  `check.py`.
- Done means all of these pass: `cargo test -p raptorpath` (with `--features sim,test-seams` for the sim
  tests); `hint_deny_list` and `rho_deny_list`; `build_visualizer.sh` (the size does not enter the model; it must
  stay green); `tools/l1` tests. Report: the diff stat, the deny-list counts before and after, the identity
  result and the binid line. Do not push or merge unless the coordinator's brief says so.
