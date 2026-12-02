# c8 store room and placement temperature: plan 70 (pre-registration, 2026-12-02, before any row)

Draft in progress. This commit registers only section 7, the simulator screen for part B, before any screen row
runs. The VM sections follow in later commits, before any VM contact.

## 7. Simulator screen for part B (registered before any screen row)

`store-coupling.md` §4 asks for a simulator screen before the VM sweep: `sim_full_store.rs` with
`RWM_STORE_PATH_POOL` and `RWM_PLACE_T`, 2 seeds per arm. It runs on github/main `d1fdb8d8` (which carries
`sim_full_store.rs` since the full-store merge `b96bfebf`), in Docker, `--release --features sim,test-seams`.

**Arms.** T ∈ {0.075, 0.15, 0.30} × W ∈ {96, 128, 160, 192, 256, 320, 384, 448, 512, 640, 768}, arm
`T<ttt>W<W>` = `RWM_PLACE_T=<T> RWM_STORE_PATH_POOL=<W/2>`, plus one control per T, `T<ttt>CTL` =
`RWM_PLACE_T=<T> RWM_STORE=2048`. Seeds 42 and 7: 36 arms × 2 = 72 rows, 600 MB, the harness's default cell.
- **Why W below 192 here.** The sim's legs are shorter than the VM's (leg 0 one-way 2 + U[0, 6) ms against
  5 ± 3 ms), so its knee is expected lower; W 96–160 keep a T = 0.30 knee inside the grid.
- **Why a static control here and not the VM's pool control.** The sim's law does not latch: its cap swings
  between about 1 100 and the 4 096 ceiling and pauses the source on 0.11–0.20 of source ticks
  (`full-store-holes.md` §2, §3g), so a pool control would put the swing into the plateau. `RWM_STORE=2048`
  is a static store above every grid W. A grid W ≤ 768 is below the swing's floor (≈ 1 100), so the pool
  ceiling binds there all the time and those arms are static too (checked by S2).

**Readout** (`reg-c8-store-place/screen.py`): per row the goodput (600 MB over the virtual completion time),
the slow leg's LATE (t ≥ 15 s) share of first-source placements from `[C8CONV-S] sp=`, and `pin_src` and C
(`waits.row_readout`). Arm medians over the two seeds; per T the map gp/ctl against W and W₉₈, the first
upward 0.98 crossing (`coupling.py` `point`).

**Clauses:**
- **S1, T acts on the split (the premise, measurement discipline 14).** At ≥ 2 of W ∈ {256, 320, 384}
  the arm-median slow-leg share is ordered share(0.075) < share(0.15) < share(0.30). Placement's softmax
  sharpens toward the cheaper leg as T falls; at a static store below the flat edge the fast leg cannot
  queue its way around that.
- **S2, the grid is static.** Every grid arm reads arm-median `pin_src` ≥ 0.9.
- **S3, the knee (reported).** (d2) predicts W₉₈(0.30) < W₉₈(0.15) < W₉₈(0.075), with the ratios to
  W₉₈(0.15) inside the ratios of `store-coupling.md` §4's VM bands: 0.075 → 476/414–728/414 = 1.15–1.76,
  0.30 → 250/414–336/414 = 0.60–0.81. (d1) and (a) predict both ratios inside 0.85–1.15.

**Go/no-go.** Part B goes to the VM iff S1 holds. If S1 fails, the knob does not move the split in the
model and a VM sweep would measure noise: part B is not run and the owner gets the rows. S2 failing makes
S3 UNREAD; S3 decides nothing (the sim is not the VM, below), and no VM prediction changes with it.

**What the screen cannot show.** The sim's loss is per-datagram GE at about half the VM's run length, its
queues are 1.25 MB against netem's skb-counted limit (about 6× and 3.5× that in bytes), it adds about
1.7 points of drop-tail loss on leg 0, and its cap does not latch (`full-store-holes.md` §2, §3g). So the
sim's knee location and the size of its shift are not the VM's; only the direction and the ordering carry.
