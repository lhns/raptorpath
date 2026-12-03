# paper-p2: the placement cost lines (A.4) and the bbr_rs min-filter sign (§8.4)

Status: DERIVATION, paper text only. No engine change, no VM contact. Node `model-fix-paper-p2`,
law-ledger rows K05 (placement cost) and K10 (bbr_rs).

Trees read:
- **main** `f5b86db9` (the paper and the shipped engine);
- **gate** `github/handoff-gate` `43a70ae8` (merge-base with main `944e7494`). The gate changes
  `scheduler/place.rs` (+35/−7) and `transport/bbr_rs.rs` (+1 249/−105), and leaves
  `scheduler/path.rs` unchanged. Its `scheduler/mod.rs` diff only adds `active_ids` and
  `best_source_path_among`. It changes no paper text.

Every code line below is quoted at a named sha. Line numbers were re-grepped on these trees.

## 1. Placement cost (K05)

### 1.1 The sentence and the formula

The sentence (§5.7): every source and repair symbol is placed by one continuous marginal-cost rule,
sampled as a softmax. The cost of leg i is its expected completion time in units of the fastest
leg's RTT, plus the dial-weighted correction burden, plus (repairs only) a fate-sharing penalty.

```text
   P(i)  ∝  exp( −(c_i − min_j c_j) / T )
   c_i   =  E_i⁺ / ref  +  w_bw(δ)·r_i  +  V_i
   E_i   =  (I_i / W_i)·s_i  +  (½ + ε̂_i)·ŵ_i
   ŵ_i   =  wire_i  ?:  min_j wire_j  ?:  s_i
   s_i   =  srtt_measured_i  ?:  min_j srtt_measured_j  (RWM_COLD_PLACE on)  ?:  srtt_i (seed)
   ref   =  max( min_j s_j , 1 ms )
   r_i   =  ε̂_i / (1 − ε̂_i) ,   10.0 when ε̂_i ≥ 1
   V_i   =  w_div·fate_i                                  (RWM_PLACE_WDIV_DERIVED off, shipped)
   V_i   =  fate_i·(p_BB,i − ε̂_i)⁺·s_i / ref               (arm on; GE estimate valid, else the line above)
   w_bw(δ) = clamp( ½ − ¼·log₁₀(δ/δ_auto), 0, 1 )
```

`?:` is an information-availability chain (the next term is read only when the previous one has no
measurement), not a mode.

### 1.2 Symbols and provenance

| symbol | meaning | provenance | code (main `f5b86db9`) |
|---|---|---|---|
| T | softmax temperature 0.15 | open constant (§11.2 row `PLACE_TEMPERATURE`); derived form `(√6/π)·σ̂_e/ref` | `place.rs:18` `pub(crate) const PLACE_TEMPERATURE: f64 = 0.15;` |
| I_i, W_i | in-flight count, cwnd | measured (scheduler state) | `path.rs:443-444` `let cwnd = self.cwnd.max(1) as f64; (self.in_flight as f64 / cwnd) * srtt + (0.5 + eps) * wire` |
| s_i | Copa app-echo srtt, or the cold chain | measured; the cold link is another leg's measurement (anchor-hygiene rule 1) | `place.rs:225-230` `p.srtt_measured() … .or(cold_srtt) .unwrap_or_else(\|\| p.srtt().as_secs_f64())` |
| ŵ_i | quinn's packet-timed RTT of leg i, chain | measured (ADR-0073 wire price) | `place.rs:275` `let w_hat = p.wire_rtt().map(\|d\| d.as_secs_f64()).or(wire_min).unwrap_or(s_i);` |
| ε̂_i | leg loss estimate | measured (estimator) | `path.rs:442` `let eps = self.estimator.loss_rate();` |
| ref, 1 ms | fastest leg's s, floored | the floor is a resource bound (division guard); gauge `ref_fl=` | `place.rs:38` `PLACE_REF_FLOOR_SECS: f64 = 0.001`; `:239` `.max(PLACE_REF_FLOOR_SECS)` |
| E_i⁺/ref | load term | derived (§5.7) | `place.rs:321-322` `let e_i = self.place_e(p, cold_srtt, wire_min).max(0.0); let load = e_i / ref_srtt;` |
| r_i, 10.0 | correction burden, dead-leg clamp | r derived; 10.0 open constant (§11.2), gauge `cold_r=` (0 on 31 807 `[ETA]` lines) | `path.rs:395-400` `if eps >= 1.0 { return f64::INFINITY; } eps / (1.0 - eps)`; `place.rs:347` `let r = if cold_r { 10.0 } else { r };` |
| w_bw(δ) | the dial weight | declared dial (pinned bit-exact {0, ½, 1} at Realtime, Auto, Bulk) | `scheduler/mod.rs:91-93` |
| w_div, fate_i | 1.0; share of covered symbols on i | w_div open constant (§11.2); fate measured | `mod.rs:93` `w_div: 1.0`; `place.rs:349-353` |
| derived V_i | arm 3 | derived form (§5.7, §11.2 `w_div` row); p_BB = 1 − p_bg | `place.rs:367-371` `fate * (1.0 - ge.p_bg() - p.estimator.loss_rate()).max(0.0) * srtt_i / ref_srtt` |
| sum | — | — | `place.rs:372` `load + w_bw * r + div` |

### 1.3 What the paper says now (f5b86db9) and the findings

- **A.4 (`fec-arq-model.md:5278-5279`) is stale in two places.**
  - Its E_i line reads `(in_flight_i/cwnd_i)·srtt_i + srtt_i/2 + ε_i·srtt_i`. That is the pre-ADR-0073
    echo price. The code prices `(½ + ε̂_i)·ŵ_i` on the wire RTT (`path.rs:444`, `place.rs:275`).
  - Its c_i line carries `(E_i − min(S, 9/8·srtt_i))⁺`. So does §5.7's L_i line (`:2051`, "S = 0 by
    default").
- **The S term is dead.** S was `RWM_PLACE_SLACK`, removed (§10 table, "Place-slack … `cc15b83` …
  removed"). The arm's introducing commit is `d39e30d7` ("cost_i = max(0, E_i − S)/ref … S=0 =
  shipped bit-exact"; `git log --all -S RWM_PLACE_SLACK`). `grep -rni place_slack raptorpath/src`
  finds only the retired-gate list in
  `gates/tests.rs:100`. No S exists in `place_costs` on either tree. With S = 0 the term is E_i⁺,
  which is what the code computes (`.max(0.0)` at `place.rs:321`). Recommendation: drop S from both
  lines. Keeping it describes a knob that cannot be set.
- **§5.7's E_i, B_i and V_i lines already match the code.** Only A.4 needs new E_i and c_i lines.
  §5.7's L_i line needs S dropped too. That edit sits outside this node's literal scope, but it is
  the same symbol and should land in the same commit.
- **Symbol clash (pre-existing).** A.4 and §5.7 also use `s_i` on the removed X_i line, where
  `s_i = [(now + E_i) − F̂]⁺` is a lateness, not an srtt. The proposed A.4 text keeps `s_i` for the
  srtt, as §5.7's "shipped price" block does. The X_i line (an archived arm) should rename its
  lateness, e.g. to `λ_i`, in the same commit.

### 1.4 Shape checks

- **Units.** E_i, s_i, ŵ_i and ref are in seconds, so every term of c_i is dimensionless. T is
  therefore in units of ref (§5.7, "units" paragraph).
- **Order in N.** c_i reads leg i's own state plus two cross-leg minima, ref and the ŵ fallback. Each
  minimum is O(N) per placement, and c_i itself is N⁰.
  - **N = 1:** ref = max(s_1, 1 ms) and the softmax has one candidate, so P(1) = 1 for any c_1.
  - **N = 2 (absolute):** two warm legs with ε̂ = 0, I = 0, s_0 = ŵ_0 = 10 ms, s_1 = ŵ_1 = 40 ms and
    ref = 10 ms give c_0 = 0.5 and c_1 = 2.0. At T = 0.15, P(0) = 1/(1 + e^(−10)) = 0.99995.
- **Monotonicity.** ∂c_i/∂I_i = s_i/(W_i·ref) > 0. c_i rises with ε̂_i through both E_i and r_i, and
  w_bw falls in δ.
- **Clamps and their gauges (all exist).**
  - `ref_fl=`: the 1 ms floor;
  - `cold_r=`: the 10.0 clamp, measured 0;
  - `w_cold=`: the ŵ fallback;
  - `cold_ge=`: the s_i seed, 0.036 of c1d's first 0.3 s;
  - w_bw's clamp to [0, 1] binds at and beyond Bulk and Realtime by construction (it is the dial's
    range). Its continuity across those presets is pinned by
    `scheduling_weights_are_the_dial_not_a_mode`.
- **NO-MODE-SWITCH.** No hint, δ or ρ branch. w_bw is a continuous function of δ, and the two arms
  (`RWM_COLD_PLACE`, `RWM_PLACE_WDIV_DERIVED`) are default-off env arms, not dial branches. This node
  changes text only, so no new continuity test is owed. An engine change to this law would carry the
  ±2 % preset test on w_bw and c_i (CLAUDE.md enforcement list).

### 1.5 Which tree each text matches

- **main:** the A.4 lines below match `f5b86db9` exactly.
- **gate (`43a70ae8`):** the cost lines match, shifted by 33 lines.
  - `place.rs:306-310` is `place_e`, with `let w_hat = …` at `:308`;
  - `:321` is `place_costs`;
  - `:380` is `let r = if cold_r { 10.0 } else { r };`;
  - `:405` is `load + w_bw * r + div`.
- **The gate's one delta is the candidate set.** `place_symbol_among` (`place.rs:107-128`) applies
  the same costs and the same softmax to the paths the hand-off gate admits: open paths for a first
  send, spare paths for a repair. With none admitted it falls back to `place_symbol`. In its own
  words: "the same law on the restricted set …, not a re-pricing".

## 2. bbr_rs min filter (K10)

### 2.1 Three trees, three filters

- **main `f5b86db9` is the pre-§48 port**, which §8.4's law box does not describe.
  `bbr_rs.rs:736-738`:

  ```rust
  if self.is_min_rtt_expired(now, app_limited) || self.min_rtt > rtt.min() {
      self.min_rtt = rtt.min();
  }
  ```

  Here expiry is "10 s since the last ProbeRtt start" (`:518-524`). The sample is quinn's lifetime
  `rtt.min()`, and the comparison is strict. §8.4's "What changes against the port" list (items 2–3)
  already describes this code correctly, with line numbers that match main.
- **The §48 candidate, `c407bd99` (the commit §8.4's box was written for).** `bbr_rs.rs:833`:

  ```rust
  if self.min_rtt_stamp.is_none() || r_e <= self.min_rtt || min_rtt_expired {
  ```

  ProbeRtt entry is at `:611`, `if min_rtt_expired && !self.exiting_quiescence && self.mode != Mode::ProbeRtt`,
  and T_R = 200 ms is at `:627`. Against this commit the box is right except for one sign: it prints
  `r_e < m̂`, the code reads `<=`.
- **gate head `43a70ae8` (after `0dbb8267`, one-round ProbeRtt, and `d3697f66`, per-packet app-limited
  marking).** `bbr_rs.rs:1042`:

  ```rust
  if self.mode != Mode::ProbeRtt && (self.min_rtt_stamp.is_none() || r_e <= self.min_rtt) {
  ```

  - `or expired` is gone from the filter, and the update is suppressed during ProbeRtt.
  - ProbeRtt entry (`:789`) is `if min_rtt_expired && self.mode != Mode::ProbeRtt`. `exiting_quiescence`
    is gone.
  - The window is `get_target_cwnd(K_PROBE_RTT_GAIN)` with `K_PROBE_RTT_GAIN = 0.75` (`:867-869`,
    `:1404`), on the pre-expiry m̂.
  - ProbeRtt holds `probe_rtt_rounds` clean rounds after the drain moment
    (`bytes_in_flight < probe_rtt_cwnd + mtu`, `:807`). The rounds are keyed on packet numbers
    (P_d, E) (`:815-829`), with `RWM_BBR_PROBERTT_ROUNDS` defaulting to 1 (`:1234-1236`).
  - On exit, `m̂ ← min r_e over the round`, kept if the round had no sample, and `t_m ← a_e`
    (`:830-833`). The 200 ms timer is gone.
  - App-limited (`d3697f66`, `:316-319`, `:359`, `:401-406`): a sample is app-limited if quinn's ack
    bit is set or the packet was sent inside an app-limited bubble, which opens at
    `delivered + in_flight` and closes when `delivered` passes that mark.

### 2.2 The sign: what `≤` does, and its provenance

- **With tied samples,** which a quantised clock produces, `≤` restamps t_m on every recurrence of the
  minimum, so the filter never expires while the minimum recurs. `<` restamps only on a new minimum,
  so it expires W_m = 10 s after the first sample, and again after every ProbeRtt exit.
- **Test (gate):**
  `tied_min_rtt_samples_keep_the_filter_fresh_under_le_and_would_fire_probe_rtt_under_lt`
  (`bbr_rs.rs:1816`) asserts no ProbeRtt in 40 s of tied samples under the shipped `≤`, and models
  the strict rule.
- **Provenance: `≤` is not the cited filter.**
  - The code comment calls `≤` "v1 `bbr_update_min_rtt`".
  - The W1r2 derivation (main, `raptorpath/docs/derivations/w1-round2-probertt.md:64`) says: "to
    verify: v1 `bbr_update_min_rtt` uses `<`; v3-07 quotes `<`". Its external-practice list quotes
    draft-ietf-ccwg-bbr-07's test as `RS.rtt < BBR.min_rtt || BBR.min_rtt_expired`.
  - So the shipped `≤` is a **deviation from both cited BBR versions**, not a citation. Its only
    recorded rationale is the tie test: a quantised a_e clock produces ties, and `≤` lets a
    recurring minimum keep the filter fresh.
  - This derivation did not re-read `tcp_bbr.c`.
- **Alternatives (a pick for the coordinator):**
  - **(i) Recommended:** the paper prints `≤` and its provenance cell says "deviation from v1/v3
    `<`: tied samples on the quantised ack clock restamp t_m (test `tied_min_rtt_samples_…`)". No
    binary change.
  - **(ii)** The code moves to `<`, matching the citations. That is a behaviour change: ProbeRtt
    fires every 10 s under ties, on every cell where the window binds, which is already every
    period at c2/c8 (W1r2 §1(a)). It needs a binid line and a guard.

### 2.3 The one-round ProbeRtt: derived on main, absent from the paper

- The gate's module comment (`bbr_rs.rs:50-53`) cites `docs/derivations/w1-round2-probertt.md`. No
  ref has that path. The derivation exists in the old layout, at
  `raptorpath/docs/derivations/w1-round2-probertt.md` (`e295a8b9`, review fixes `22574061`). It is
  on main and on gate-step2, but **not on `github/handoff-gate`**. The comment's path is dangling and
  should be re-pointed.
- Its §2 "The chosen form" is the law the gate code implements:
  - expiry enters R without resetting m̂;
  - W_R = max(f·b̂·m̂, min_cwnd) on the pre-expiry m̂;
  - drain moment P_d, round end E, exit at max_acked ≥ E;
  - on exit m̂ := m̃ = min r_e over the round, and t_m := a_e.
  - Its §0 gives the cost formula, `C_R = (R̄₀ − f·(b̂/L)·m̂_R)·(1 + T_clean/R̄₀)/P`.
- Paper `:3268` mentions "W1r2". The law box (`:4040`, `:4047`), the T_R row (`:4055`) and two
  stability bullets (`:4113`, `:4155`) still describe the 200 ms timer. So the paper owes the
  transcription, not a new derivation.
- R = 1 is a declared dial value (ledger K10: "`RWM_BBR_PROBERTT_ROUNDS` = 1 declared"). f = 0.75 is
  the port's value, kept (W1r2 §1(b)).

## 3. Proposed paper text

### 3.1 A.4, for main (target: `docs/fec-arq-model.md` Appendix A.4, exists on f5b86db9 at `:5259`)

Replace the two lines `c_i = …` and `E_i = …` (`:5278-5279`) with:

```text
   c_i  =  E_i⁺/ref + w_bw(δ)·r_i + V_i ,  ref = max(min_j s_j, 1 ms)                 place_costs
   E_i  =  (I_i/W_i)·s_i + (½ + ε̂_i)·ŵ_i ,  ŵ_i = wire_i ?: min_j wire_j ?: s_i       place_e, expected_delivery_load_at
   s_i  =  srtt_measured_i ?: min_j srtt_measured_j (RWM_COLD_PLACE) ?: srtt_i          place_srtt_of
   r_i  =  ε̂_i/(1 − ε̂_i)  (10.0 at ε̂_i ≥ 1) ;  V_i = w_div·fate_i  (repairs; w_div = 1.0)   place_costs
```

**§5.7, same commit (optional but recommended).** `:2051` becomes
`L_i  =  E_i⁺ / ref     completion-time term (the slack S of RWM_PLACE_SLACK is removed, Section 10)`.

### 3.2 A.4 delta when the gate merges

Append one line:

```text
   hand-off gate:  P(i) over the admitted set only (first send: open paths; repair: spare paths; none admitted ⇒ all)   place_symbol_among (RWM_HOFF_GATE)
```

### 3.3 §8.4 min filter, for main (target: §8.4 "The substrate's window law, fixed", `:4039`)

**Coordinator review note.** The `≤` box below matches the §48 candidate and the gate head, not main
(main: `bbr_rs.rs:736`, strict, lifetime `rtt.min()`). Applied before the gate merges, it would make
the paper disagree with main. So only A.4 (§3.1) can land now; the §8.4 sign lands with the gate
merge (with §3.4), or main's box is rewritten to describe the strict lifetime minimum in the meantime.

The box describes the §48 candidate (`c407bd99`), which main does not carry. Fix the sign to match
that candidate:

```text
      if r_e ≤ m̂  or  expired :   m̂ ← r_e ,  t_m ← a_e          (m̂ = none until the first event; ≤ keeps a recurring minimum fresh)
```

Under pick (i), add to the m̂ row of the symbol table: "`≤`, a deviation from v1/v3's `<`
(draft-ietf-ccwg-bbr-07; v1 to be checked, O2): tied r_e samples on the quantised ack clock restamp
t_m, so a recurring minimum keeps the filter fresh (`bbr_rs.rs` c407bd99:833; test
`tied_min_rtt_samples_…`)". Under pick (ii) the box keeps `<` and the code changes instead.

### 3.4 §8.4 delta when the gate merges (`0dbb8267`, `d3697f66`)

Replace the filter line, the ProbeRtt entry line and the ProbeRtt window line with:

```text
   min-RTT filter:   if mode ≠ ProbeRtt ∧ (m̂ = none ∨ r_e ≤ m̂) :   m̂ ← r_e ,  t_m ← a_e
                     expired  =  a_e − t_m > W_m
   ProbeRtt entry  ⇔  expired ∧ mode ≠ ProbeRtt
   ProbeRtt:  W = f·b̂·m̂ (m̂ the pre-expiry model, f = 0.75), held for R clean rounds after F < T(f) + MTU;
              on exit  m̂ ← min r_e over the round (kept if none),  t_m ← a_e          (R = RWM_BBR_PROBERTT_ROUNDS, default 1)
   app-limited:  a sample is app-limited iff quinn's ack bit ∨ its packet was sent inside the bubble
                 opened at delivered + F by an app-limited ack event                        (d3697f66)
```

Table and prose edits:
- delete the T_R row;
- add `R | 1 | declared (ledger K10)`;
- the g_r row stays, renamed f;
- the `:4113` bullet becomes "ProbeRtt (f = 0.75) lasts R rounds (1 by default), so the 10-round max
  filter loses at most one round's samples";
- the `:4155` bullet becomes "the ProbeRtt dip (f = 0.75 for one round per ≤ 10 s)".

Cite `raptorpath/docs/derivations/w1-round2-probertt.md` §0 and §2 for the law and its cost
formula.

## 4. Proposed ledger text

- **K05.** `paper:` "A.4 matches the code after paper-p2 §3.1 (E_i on the wire RTT, the dead S term
  dropped in A.4 and §5.7)". `verdicts:` drop DIVERGENT once the text lands; UNDERIVED (10.0, the 50 ms
  seed) and DISHONEST-INPUT (I/W, wire_i) stay.
- **K10.** `loc:` re-point from `github/bbrrs-r3 d1fadd7c` to "main `f5b86db9` is the pre-§48 port
  (`bbr_rs.rs:736`, strict, lifetime `rtt.min()`); candidate c407bd99:833 (`≤`); gate 43a70ae8:1042
  (`≤`, ProbeRtt-guarded, one-round ProbeRtt)". `paper:` "§8.4 sign fixed with the deviation stated
  (paper-p2 §3.3); one-round ProbeRtt transcribed from w1-round2-probertt.md at the gate merge".
  `derivation:` "`≤` is a deviation from cited v1/v3 `<`, not cited".

## 5. Open items

- **O1.** The gate's module comment cites a non-existent path for the W1r2 derivation. Re-point it
  to `raptorpath/docs/derivations/w1-round2-probertt.md`, or move the file into `docs/derivations/`
  in the layout migration.
- **O2.** Read `tcp_bbr.c` `bbr_update_min_rtt` for v1's sign, and name the kernel version in the
  provenance cell. W1r2 records it as "to verify".
- **O3.** The sign pick (i) or (ii) of §2.2.

## Node close

- The node closes on this doc plus one paper commit carrying §3.1 and §3.3 (main text), with K05 and
  K10 re-pointed, once the §2.2 pick is made.
- §3.2 and §3.4 are gate-merge deltas. They belong to the gate's merge commit, not to this node.
- The one-round law's derivation exists on main (W1r2), so the gate's merge owes a transcription
  into §8.4, not a new derivation.
