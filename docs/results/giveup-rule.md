# Give-up rule for data already sent (place 3 of "allow loss"), 2026-12-24

Read-only: no build, no VM, no branch, no commit. Sources are named inline. Scripts used for the row numbers:
`evidence\giveup-rows.py` (run from `evidence\release\entr-outage-vm2`, one row directory per argument).

## Verdict

**No form closes without the owner declaring X.**

**X:** how much later than its own normal delivery a resent Realtime tunnel packet may arrive and still be worth sending. This is the late-copy ratio m, with m ∈ [1, ∞].
- m = 1: Realtime never resends; proactive repair is the only recovery.
- m = ∞: today's ρ = 1 behaviour.

**Owner reading to confirm.** Read literally, the owner's 2026-12-25 sentence "for realtime, we want to allow loss" means m(Realtime) = 1.
- Any m below about 3 has the same effect on an unqueued path: no resend qualifies (§2.3).
- Auto and Bulk stay at m = ∞. ADR-0090 decided that ("every preset names ρ = 1"), and that decision stands there.
- Objects (perf, the native API) stay at m = ∞ at every hint. An object with a piece given up is a failed transfer, not a late one.

**In practice X is a yes or no.** Any m below about 3 means no resend on an unqueued path. So the owner's real choice is: "Does Realtime resend lost tunnel packets: yes (today) or no (proactive repair only)?" Values of m strictly between 1 and ∞ matter only for an application-set point.

**H cannot set m.**
- H prices how long other packets wait for the hole; m prices the hole's own data.
- H = 0 says order does not matter, and that makes a late copy more usable, not less. An inner TCP flow at H = 0 still needs the copy: without it the hole is a loss, not a reordering.
- So reading "H = 0" as "give up" would turn every Realtime reordering into an inner loss. m is the owner's second value at the same named points, not a consequence of H.

The candidate ("m = 1 + 1/δ, derived from U, no new dial") does not survive verification (§2). Once X is declared, the form is §1.

## 1. The form X closes

**Sentence.** A lost packet is resent only while the resend would arrive at most m times later than the packet would normally have arrived. Otherwise the sender gives it up and tells the receiver, by the floor, that it will not come.

```text
   resend s   ⇔   a(s) + ô  ≤  m · ( q(s) + ô_p(s) )          otherwise: verdict on s, s ∈ V, F advances
   a(s)  = now − t_h(s)                                         age since hand-over
   q(s)  = t_send1(s) − t_h(s)                                  s's own intake wait
   ô_p   = srtt_p − RTprop_p / 2                                 one-way delay of path p (ô: the resend's path)
```

| symbol | provenance |
|---|---|
| m | **owner-declared** (X), one value per named point, like H. m = ∞ is the identity through IEEE arithmetic (`x ≤ ∞` is true), so no branch on ∞ is needed |
| t_h | measured. The entrance stamps it at the fd read (`t_read`, `tun/mod.rs` `read_packet`, the CoDel sojourn origin). On memory devices it is the application's hand-over |
| t_send1 | measured: the store's send time (`retransmit_buffer`) |
| ô_p | a declared split (three-knobs Q18: queueing assumed on the data direction). srtt_p and RTprop_p are measured per path |

**Reach.**
- **First copies pass by the same formula, with no carve-out.** For a first copy a(s) = q(s) on its own path, so the ratio is 1 ≤ m for any m ≥ 1. m < 1 is outside the domain.
- **At the declared values, no estimate decides anything.**
  - A hole is first reported at a(s) ≥ q(s) + RTT_p(s), so at m = 1 the left side always exceeds the right, whatever the value of ô.
  - At m = ∞ the right side is ∞.
  - So ô's split, the per-path srtt and the defects of `rec-shed-d-defects` (lossiest-path input, 50 ms seed, refresh only on source sends) cannot move a decision at m ∈ {1, ∞}.
  - They matter only for an application-set 1 < m < ∞. That case needs the N = 1 and N = 2 absolute tests and the per-path inputs (CLAUDE.md core rule) before it ships.
- **The anchor contains neither the resends nor the queue it judges.**
  - The anchor is s's own first-copy delay, fixed at its first send. It is not a running mean, so it cannot ratchet.
  - A running population mean would ratchet, and it would also refuse slow-path first copies (§2.2).
- **Sites and timing.** The verdict is taken only at the instant the hole law would fire the resend, after its per-path flight test has judged s lost.
  - The sites are `serve_gaps` (the NACK site, `sender_phases.rs` ~375), the tail sweep and the request arm. The rule replaces `shed_allowed`/`shed_deadline_us` there, and it reads no ρ and no budget.
  - It is never taken on a raw gap report. On main the shed check sits before the flight test, so at N = 2 a gap report from the fast path would give up a slow-path first copy still in flight.
  - So the N = 2 absolute test (a fast-path report must not give up a slow-path copy in flight) applies at m = 1 too.
- **Continuity (CLAUDE.md).**
  - The rule reads no δ, no ρ and no hint; m is a dial value.
  - The hint → m map is a `preset` row, the same as H. It raises `hint_deny_list`'s ALLOWED_COUNT_MAX, which needs the ADR to authorise it.
  - The ±2 % nudge tests go on m. At m = 1 they are trivial: no resend on either side.
- **The resend displaces nothing (assumed).** Under a backlog a resend takes the slot of a fresh unit. At m ∈ {1, ∞} this changes no decision; it is open for an application-set m.

## 2. Verification of the candidate (why δ cannot set m)

### 2.1 The arithmetic holds

Take the paper's score, `u = ln g − δ·ln d` (form `offbulk-v3`), with d an arithmetic mean over N units. Resending one unit instead of giving it up gives `Δln g = +1/N` and `Δln d ≈ (d_late − d̄)/(N·d̄)`. So the resend pays iff `d_late ≤ d̄·(1 + 1/δ)`: ×1.02 at Realtime, ×3 at Auto and ×201 at Bulk.
- The arithmetic mean is the right reading of the paper's d, which is a row mean of `[DIAG]` ticks (`threadp1_parse.inorder_delay`).
- A mean of ln d would give `e^(1/δ)` instead: 1.020, 7.39 and about 10^87.
- The two readings agree only at Realtime.

### 2.2 It proves too much: the same marginal refuses first copies

A first copy is the same kind of choice (send it, or drop it at the intake), and the same marginal judges it against the same pooled d̄.
- On the soak links (one-way 20 ms and 40 ms, capacity 13.7 : 6.8), the pooled one-way mean is about 2/3·21 + 1/3·43 ≈ 28 ms before queueing.
- A slow-path first copy is 43/28 ≈ 1.5 times the mean. That is above 1.02, so U at δ = 50 says to stop using path 1.
- Exempting first copies ("never tested") is a carve-out that the derivation does not support.

So the per-row U is a score for comparing builds, not a per-packet decision law. Anchoring on s's own first-copy delay (§1) removes the contradiction, but it also removes the link to U, so the 1 + 1/δ value loses its provenance.

### 2.3 At Auto it sits exactly on the ARQ edge

A lost packet's first resend arrives at about `q + RTT + gap + owd`. That is the paper's ARQ latency, 1.5·RTT, or 3·owd on a symmetric unqueued path. 1 + 1/δ_Auto = 3 is that same number.
- Whether Auto keeps ordinary ARQ then depends on the anchor (one-way propagation fails, mean in-order delay passes) and on the gap and ack delay.
- On the soak links the first resend lands at about 63 ms (path 0) or 123 ms (path 1), plus the gap.
  - Anchored on the tunnel's in-order delay (65–66 ms before the cut on Auto rows a10r1, a30r1 and a30r2 of `entr-outage-vm2`; ×3 ≈ 195 ms), every first resend passes.
  - Anchored on the pooled one-way mean (about 28 ms; ×3 ≈ 84 ms), path 0's pass and path 1's are refused.
  - So the anchor alone decides Auto's ARQ.
- At Bulk, ×201 of 28–92 ms gives 5.6–18 s. That gives up data inside the 20 s and 30 s outages (soak both-path, `entr-outage` b30).
- So "no new dial" would reverse ADR-0090 at Auto and Bulk. That is not what the owner asked for ("for realtime").

### 2.4 What the 1/N benefit misses: content that resends

The rows that would score a Realtime give-up are inner TCP. That covers every VM Realtime row: goodput, `ping`, and a 0.95 goodput rail.
- For content that resends, giving a packet up never saves its delay: the inner sender resends it later, after its own detection, and cuts its window. So for that content, giving up is worse at every δ.
- The tunnel cannot tell content apart: it has no TCP parsing, by design (ADR-0094). That is why m is the owner's, not U's.

### 2.5 D(δ) on main, against the candidate

- **Formula.** `D = min(b(δ), 2)·RTT`, where `b(δ) = clamp(2^(−½·log₁₀(δ/0.5)), ½, 2)` (`shed.rs:29`, paper §5.3/§5.6).
  - It is measured from the original send.
  - The engine reads the EWMA RTT of the lossiest path, where the paper says the largest RTprop.
- **Provenance.**
  - b is log-linear through the named points (½, 1, 2).
  - D's justification ("a retransmit fired at age > D arrives after the receiver's own δ-horizon give-up", `shed.rs:9`) matches it to the receiver hold `shed_recv_hold = b·SRTT`, which is defined by the same b. That is circular, not derived from U.
- **What survives after ADR-0090.**
  - The give-up path (`shed_allowed`, budget 1 − ρ, `shed_armed = !reliable`) and `shed_recv_hold`/`recv_shed_on` are reachable only on the experimental ρ < 1 seat. They are dormant at every preset.
  - `contract_stall_s` still reads `shed_deadline_us` (store law, `RWM_THREE_TERM`, default off).
  - The span law's D (A*) is live, but it is a coding horizon, not a give-up age.
- **Shape.**
  - Both rules fall with δ.
  - D's range is a factor of 4 in round trips (½ to 2), clamped. The candidate's range is about 200, unclamped, in units of mean delay.
  - At Realtime both rules give up every hole at its first report, since ½·RTT is less than the detection time.
  - At Auto both put the cut at the first resend (D = 1 RTT from send, against a first report at RTT plus the gap).

## 3. Same queue? (c)

**Yes.** For kernel-TUN traffic the entrance flow stage is the only place unsent data waits.
- The engine calls `read_packet` only when it admits a packet, and the backlog stays in the stage's per-flow queues.
- CoDel judges sojourn from the same fd-read stamp `t_read` (`tun/mod.rs` `read_packet`; `tun/entrance.rs`).
- The three-knob intake rule (dequeue expiry `a + R ≥ T`, wait limit w) would therefore act on the same heads, at the same dequeue, on the same stamp: two laws on one queue.
- At T = ∞ that rule is inert, so there is no conflict today. Any later finite-T intake rule has to be one law together with the entrance target, not a second one.
- The give-up rule above acts on a disjoint set: sent data in the store. Place (2) stays the entrance's, and place (3) is §1.
- Memory devices (perf, the native API) have no stage. Their intake is the application's channel.

## 4. Cost at Realtime today: ρ = 1, no give-up (d)

**The brief's premise is off.** The outage rows in `soak-03-vm2`, `quinn-bump-vm2` and `iw10-v4-vm2` are all **Auto**:
- `soak.sh` hardcodes `--protocol-hint auto`, and the soak-03 server log shows `protocol_hint: Auto`;
- the quinn-bump and iw10-v4 `outage.tsv` rows are auto (quinn-bump's Realtime cells are ρ < 1 D4/LR rows, not outages).

**Where the Realtime outage rows are.** The only stored Realtime outage rows are `entr-outage-vm2` (raw data not kept) r3/r10/r30 (r1–r3 each) and r10p1:
- path 0 cut for 3, 10 or 30 s, with path 1 alive;
- a forwarded TCP download, `--rate-limit 13.7,6.8`;
- tunnel-wide order (main b3511d96, H = ∞ in effect);
- `window_reliable: true` read in each row's resolved-configuration line.

**Not measured.** No row anywhere has H = 0, a both-path Realtime outage or loss-tolerant (UDP) content, so those costs are unmeasured.

Server [DIAG] series, read with `evidence\giveup-rows.py`.
- **Cut placement.** The cut is placed at the resend jump: the first tick where at least 100 resends follow within 1 s. Before the cut the rate is about 16 per second.
- **Cross-check.** Placing the cut by `events.txt` plus `iperf.json`'s start stamp, mapped through the first data tick, lands 1.0–3.2 s after the jump on every row. That offset is the first-data criterion's lag, so the jump is used.
- **Symbol size.** Realtime symbols are 512 B (`[SYMSZ] local=512`).

| rows (L) | resends / source, 18 to 3 s before the cut | burst, resends in the cut's first 3 s | steady resends/s for the rest of the outage | resends, cut to resume + 5 s | in-order delay before → peak | source pause |
|---|---|---|---|---|---|---|
| r3r1..r3 (3 s) | 0.47 / 0.37 / 0.57 % | 912 / 1 042 / 619 | (none) | 1 070 / 1 148 / 851 | 58–68 → 394–522 ms | 0 % |
| r10r1..r3 (10 s) | 0.43 / 0.42 / 0.35 % | 994 / 992 / 708 | 6 / 24 / 52 | 1 090 / 1 218 / 1 124 | 62–69 → 377–667 ms | 0 % |
| r30r1..r3 (30 s) | 0.40 / 0.41 / 0.42 % | 1 000 / 856 / 999 | 12 / 20 / 16 | 1 379 / 1 439 / 1 530 | 66–68 → 314–877 ms | 0 % |
| r10p1 (path 1 cut, 10 s) | 0.49 % | 557 | 27 | 820 | 62 → 205 ms | 0 % |

Whole run, from the receiver's `[SUCC]` (client log):
- holes closed by a resend copy `rtx_n` = 493–809. That is 0.16–0.29 % of 270 000–312 000 source symbols, and it is a lower bound (`succ.rs`: a copy stamped before its exposer reads `orig`);
- closed by coded repair: 3 208–4 055;
- abandoned `aban_n` = 0 on every row. At ρ = 1 the frontier never passes a hole.

**Reading.**
- **The stale resends are the cost of no give-up.**
  - Each cut sends 560–1 040 resends within 3 s: the symbols in flight or queued on the dead path, re-sent through path 1. That is 0.3–0.5 MB at 512 B, about 0.3–0.6 s of path 1's 6.8 Mbit/s.
  - After the burst, 6–52 per second follow for the rest of the outage, against about 2 500–4 200 source symbols per second.
  - The burst does not grow with L; the 3 s and 30 s rows are alike.
- **The hold excursion comes from H = ∞.** The tunnel-wide in-order delay peaks at 205–877 ms within about 1–3 s of the cut, 3–13 times its level before the cut. H = 0 removes that for every flow, including the download's own, which then has any order within the flow.
- **The source pause never engaged** on these rows (paused 0 %): path 1's acks kept the outstanding count under B. A both-path outage would engage it, and no Realtime row has one.
- **For the TCP content these rows carry, those resends were not stale.** The tunnel hid the loss: inner retransmits were only 17 and 27 during the 10 s and 30 s outages (`entr-outage.md`).

**What m = 1 would hand to the inner flows** (inferred, not run).
- **The holes a resend closes become losses, unless repair would have closed them.**
  - That is between `rtx_n`/source (0.16–0.29 % over the run, a lower bound on copies) and the resends fired (0.35–0.57 % before the cut). That figure is an upper bound, because a resend that races repair still counts as fired.
  - The outage burst is added on top.
  - How much of this repair would close without the resends is unmeasured.
- **Score it against its parent.** The registration for an m = 1 change scores it against the H = 0 arm (slice (b)), not against main: at H = 0 an inner TCP already sees the hole as a reordering.
- **Rows it needs:**
  - a loss-tolerant content row: a paced UDP stream that reports delivered share and delay (the proof plan's never-built R-call);
  - an inner-TCP stop row, like slice (b)'s.
- **On today's TCP-plus-ping rows the goodput side can only move against m = 1.**

## 5. Wire: is a floor needed at H = 0? (e)

**Yes: one new control message, and it should share v13.**

**Why a floor.**
- At H = 0 delivery waits on nothing (ADR-0096's per-flow rule with H acting per flow). But the ack and retention frontier stays per seq: `next_expected`, `received_above`, and the decoder prune floor (ADR-0096 decision 4).
- At ρ = 1 the receiver never passes a hole on its own. This is verified in code, not only in the ADR text:
  - `ReorderBuffer::new_reliable` (`net/reorder.rs` on `per-flow-order`) has expiry off and `max_buffered = usize::MAX`, and its test `reliable_never_force_drains_at_capacity` pins that it never force-drains;
  - the stored Realtime ρ = 1 rows read `aban_n = 0` (§4).
- So a seq the sender abandons freezes `next_expected` for good, and three things follow:
  - the outstanding count `hi + 1 − A_rx` grows until the source pause stalls the tunnel;
  - the receiver's reorder buffer grows without bound, because the reliable buffer has no cap;
  - this is the ρ < 1 stall of `rec-evict-blocker-unresolved` ("nothing tells the receiver", `evict-fix-prechecks` item 2).
- No receiver-side rule can stand in for the floor: two deciders on different clocks are the `rec-defect-deadline-hold-mismatch` defect. One decider, the sender, must tell the other.

**The message.**

`ControlMessage::WindowFloor { floor: u64 }`
- **Direction:** data sender → receiver.
- **Meaning:** the lowest seq the sender still means to deliver; everything below it is resolved or given up.
- **Receiver:** sets `next_expected = max(next_expected, floor)` and drops its hole state below it. A late copy below the floor is delivered if it arrives, which at H = 0 it may be anyway.
- **Bytes:** a bincode `WireMessage` control frame, about 20 B (magic 4, version 4, enum tag, u64 8). It needs no per-datagram field and no MTU cut.
- **Why a message and not a header field on data:** a header field cannot resolve a lost tail with no data after it (`evict-fix-prechecks` item 3), and at H = 0 the floor's latency costs nothing in delivery.
- **Repeat:**
  - It is sent when F advances, and again on each received `WindowAck` whose `next_expected` is below the F already sent: at most one floor per ack.
  - With no acks (a lost tail), it repeats on the existing tail-sweep timer, the one that would have fired the resend. That timer's clamp(2·srtt, 25, 100 ms) is recorded debt; this adds no new constant.
- **Inert at m = ∞:** it is never sent.

**Why v13.**
- Adding a variant changes the bincode enum, so it needs a `PROTOCOL_VERSION` bump (both ends hard-refuse a mismatch, `transport/protocol.rs`).
- So it should go into per-flow-order's v13 now, unused until the give-up slice, rather than cost a v14.
- **Caveat.** The floor's form at N = 2 is not derived here: one floor sent on one path, while the other path's data and acks are still in flight. If that derivation changes the message (a per-path field, an ack echo), reserving it in v13 does not save the v14. Reserve it only if that risk is accepted.
- Note that ADR-0096 already names `adr-owd-field`'s ADR-0095 as a competing "main + 1".

**No give-up count on the wire.**
- With sender-only verdicts, the sender knows V. So ADR-0094's delivered counter becomes exact as `D − |V ∩ [0, next_expected)|`.
- That over-subtracts only late fills of seqs already given up. The error is bounded by the copies still in flight at the verdict. At m = 1 those are only the first copies the hole law wrongly judged lost, the false positives of its flight test, which `[SUCC]`'s `orig` class can gauge.
- ADR-0094's "needs a give-up count on the wire" was about receiver-side give-ups, which this design does not have.

**No re-coupling of flows.**
- `order-hold.md` §3's worry was a seq floor tying flows together. ADR-0096's rule `t_rel = max(t_avail, min(F(s), t_rel(f, k − 1)))` already takes F in its min, and F counts given-up seqs ("at ρ < 1 also given up").
- A floor only advances F, and advancing F only releases packets. So the floor term the three-knobs state found missing from §3.8 is present in ADR-0096 as F.
- The v13 code must feed WindowFloor into that F (`ReorderBuffer`'s frontier).

## 6. What it supersedes (owner decisions, for the ADR)

- **ADR-0090** at the Realtime tunnel point: "delays data … instead of dropping it" is reversed there, and only there.
- **D(δ) as a give-up age:**
  - `shed_allowed`, `shed_deadline_us` on the shed path, the 1 − ρ budget, `shed_recv_hold` and `recv_shed_on`;
  - with them ADR-0064 decision 3 and paper §5.6;
  - `contract_stall_s`'s shed term, which reads `shed_deadline_us` (store law, default off), and must say what replaces it.
- **The `rec-*` nodes:**
  - `rec-shed-d-defects` becomes moot for the give-up (the span law's D keeps its own defects);
  - `rec-defect-deadline-hold-mismatch` dissolves (one decider);
  - `rec-evict-blocker-unresolved` gets its fix direction, the floor with repeat (owner 2026-11-20), minus the budget.
- **ADR-0084's `WindowFloor` (decision 1, v11, never built)** comes back without the budget. ADR-0084 is frozen (owner, 2026-11-22), so this needs a new ADR.
- **The ρ < 1 seat and CLAUDE.md's ρ wording.** Whether the experimental ρ < 1 seat stays beside m is the owner's; this rule makes it redundant. If it goes, CLAUDE.md's ρ wording ("ρ is the retention contract …", the triangle) and `rho_deny_list.rs` change with it.
- **hint_deny_list:** the hint → m preset row (with H's) raises ALLOWED_COUNT_MAX, which needs the ADR.

## 7. Open

- X itself (§ Verdict).
- No Realtime row with H = 0, a both-path outage or UDP content exists. The m = 1 change needs those rows registered first, with the inner-TCP stop row.
- An application-set 1 < m < ∞ needs ô's split, the per-path inputs and N = 1 and N = 2 absolute tests. The displacement term is also open there.
