# Per-packet controller cost of bbr_rs on the VM (2026-12-01, after plan 69b)

Registered in reg-handoff-gate 17.5 (the per-packet bench runs after 69b's last row) and in `perf-bbrrs-ring-fix`'s done criterion: bbr_rs's net cost per sent packet at most 2x quinn BBR's, release build, VM.

- Tree: CAND `gate-step2` 0522c480 (the round-2 bbr_rs with the send-record ring), built on the VM with its own target directory under the VM lock, after 69b ended (no rows running).
- Command: `cargo test --release -p raptorpath --lib nsbench48_gate -- --ignored --nocapture` (cargo 1.96.1, 10 cores, load 0.0).
- Result: quinn 104.73, bbr_rs 166.52 ns/packet net of the driver (noop 31.84); ratio 1.59 against the limit 2.00: PASS. Round 1 read 4.9x (status 48b); the ring fix's local bench read 1.3-1.7x.
