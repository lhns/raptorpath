# ADR-0098: The delivery price λ, a declared dial: a resend is given up when U says it is worth less than the loss

## Status: Accepted for change (a) (2026-12-27): λ = ∞ at every named point, merged on its VM identity guard (frozen reg-dprice-identity; release/dpid-vm.md): goodput and content delay SAME at Realtime, Auto and Bulk on 100+50, zero give-ups and floors, CPU +0.5–3.1 % per packet (part of it the per-verdict [GIVEUP-L] logging, summarised in change (b)). Changes (b) and (c) follow as written; Realtime's finite λ is the owner's. Originally proposed 2026-12-25. Owner decisions it carries (2026-12-25, roadmap `model-three-knobs`): the model is two prices and an order dial, δ (bandwidth against latency), λ (delivery: the value of 1 % more delivered share in % of throughput; λ = ∞ never gives up, today's ρ = 1) and H (order hold, ADR-0097); r, the give-up age and the delivered share are results, never declared; late counts as lost; U = ln g − δ·ln d̄ + λ·ln σ_dlv with d̄ the arithmetic mean; Realtime may lose data, but the give-up must fall out of the laws ("just disabling resend in realtime is not the solution"); λ at Auto and Bulk is ∞, Realtime's value is declared by the owner later from a measured curve. Third slice of the three-knobs design, after ADR-0096 (per-flow order) and ADR-0097 (H). Paper §3.9. Acceptance waits on the λ = ∞ identity proof (this branch) and, for a finite Realtime value, on its VM sweep (registration `reg-delivery-price`).

## Context

- **What ρ was.** ρ < 1 promised a delivered fraction and spent the gap as a drop budget (the shed, D(δ) as a give-up age, the receiver's evicting hold). It stalls (`rec-evict-blocker-unresolved`, `rec-mixed-rho-stall`), its give-up age D(δ) is matched to a receiver hold defined by the same b(δ) (circular, `release/giveup-rule.md` §2.5), and ADR-0090 moved every preset to ρ = 1. The owner rejected both a promised fraction and a fixed preset lifetime (0.4 s) as the source of the number.
- **What the owner asked.** A delivery price in U beside δ, so that when a lost packet is worth resending follows from the two prices and the measured path.
- **What derives.** U's per-packet marginal under the arithmetic mean gives one form (paper §3.9): a resend of a one-flow seq is worth sending while its predicted delay is at most m_λ·d̄_f, m_λ = 1 + (1 + λ)/δ. It is continuous and monotone in both dials, λ = ∞ is the identity and λ = 0 is the throughput value alone.

## Decision

1. **The law** (paper §3.9), taken only at the resend site after the seq's live flight was judged lost by its own path's test and after the resend path is picked:

   ```text
   give up s   ⇔   Σ_{f ∈ s, n_f > 0} (k_f(s)/n_f)·[ 1 − μ·δ·(d_f(s) − d̄_f)/d̄_f ]  <  0 ,      μ = 1/(1 + λ)
   ```

   d̄_f is the flow's cumulative mean of first-copy delay estimates (intake wait from the fd-read stamp plus ô_p = SRTT_p − RTprop_p/2); d_f(s) is the age of s's flow-f packets plus ô of the resend path. An undefined input (an unmeasured path, an empty estimate) resends. At λ = ∞, μ = 0 and nothing is given up, by arithmetic: no test on ∞, no branch on λ, δ, ρ or the hint.
2. **λ is a declared dial.** `delivery_price` in the config file (unitless, λ ∈ [0, ∞]; TOML `inf` accepted; NaN or negative is a startup error). Unset, `config::resolve` takes the hint's named point. The sender gets the number μ, never the hint.
3. **The named points.** `ProtocolHint::named_point` (the one hint table, ADR-0097 decision 3) returns (ζ, H, λ):

   | point | λ | source |
   |---|---|---|
   | Realtime | ∞ | owner, 2026-12-25: finite, value declared later from the content-row sweep; ∞ until then |
   | Auto | ∞ | owner, 2026-12-25 |
   | Bulk | ∞ | owner, 2026-12-25 |

   The match keeps its three variant tokens in one scope, so the `preset` row is unchanged.
4. **The verdict set and the floor.** A given-up seq enters the sender's verdict set and leaves the retransmit buffer; the sent store still drains by ack only. The sender sends `WindowFloor { floor: F_w }`, F_w = min{s ≥ A_rx : s ∉ V_set}, when it advances and on each ack below it; the tail-sweep timer stays armed while F_w > A_rx and re-sends it. The receiver sets next_expected = max(next_expected, F_w) and passes every held seq below it in order; a late copy is still delivered. This revives ADR-0084 decision 1's floor without the 1 − ρ budget, G_rx or the receiver's own give-up (ADR-0084 is frozen, so this ADR carries it).
5. **No wire change.** `WindowFloor { floor: u64 }` was reserved in v13 (ADR-0096) and gets its receive rule here. A seq floor is enough because the per-flow release (§3.8.1) reads the frontier F(s); the receiver cannot know the flow of a seq it never received. Protocol stays v13. **A v13 peer built before this ADR ignores the floor:** a sender at a finite λ talking to it stalls on its first give-up. No such peer can meet a finite λ while every named point is ∞; the first finite named point must bump the version or refuse the older peer.
6. **The deny list.** The law compares a sum containing `delta_price` with zero, a δ-priced level that moves continuously with δ: one new `law` row in `raptorpath/tests/hint_deny_list.rs` (`net/giveup.rs`), and `ALLOWED_COUNT_MAX` 14 → 15, authorised here (owner approved 2026-12-26). It reads no ρ, so `rho_deny_list.rs` does not grow.
7. **The gauges.** `[GIVEUP]` (sender, `RWM_DIAG`, 1 Hz): per flow, packets given up and packets a floor has passed; floors sent and repeated. `[CTLD]` (receiver) gains `floor_rx` and `floor_late`. All 0 at λ = ∞. `[GIVEUP-L]` (sender, `RWM_DIAG`): per seq reaching the verdict, λ*(s) = δ·B/A − 1, the λ below which it would be given up (paper §3.9), at every λ: the measured give-up curve the Realtime value is read from.
8. **Built in three changes, in order.** (a) This one: λ at ∞ at every named point beside the ρ < 1 seat, proven identical (sim preset traces byte-identical, no golden re-capture; the binary changes). (b) The ρ < 1 seat deleted in its own change, an identity at every preset (all name ρ = 1): `window_reliable`, the shed and its 1 − ρ budget, D(δ) as a give-up age, `shed_recv_hold`, the evicting reorder buffer, ADR-0084's exception rows and ceilings in `rho_deny_list.rs`, and the CLAUDE.md ρ wording, which only the owner can change. (c) Realtime's finite λ at the named point, alone, scored on the content row. With a finite λ and ρ < 1 together there would be two deciders on one hole, so (c) waits for (b).

## Consequences

- **Supersedes.** ADR-0064's ρ dial and decision 3 (δ-honest shedding) once (b) lands; ADR-0084 decision 1's floor, carried here without its budget; ADR-0090 at the Realtime point only, once the owner declares a finite λ there. Until then ADR-0090 stands at every point.
- **What ρ becomes.** ρ = 1 is λ = ∞. The (δ, ρ, r) triangle of CLAUDE.md and paper §5.10 reads (δ, λ) plus H, with r, the give-up age T* = m_λ·d̄_f and the delivered share derived. The CLAUDE.md wording ("ρ is the retention contract — an INDEPENDENT dial", the triangle, `reliable = (ρ ≥ 1)` as the forbidden example, which gains `λ = ∞`) is the owner's to change with (b).
- **Degenerate on unqueued paths** (ledger row C14, DEGENERATE). The first resend lands at a geometric constant, so the outcome is piecewise constant in λ, with N + 1 bands: λ_edge(p′) = δ·(d_resend(p′)/d̄_f − 1) − 1 (99 on a symmetric path at Realtime; 61.5 and about 180 on the soak links). The Realtime value goes to the owner as a choice of band, read on rows with a standing queue and an outage, where the cut age moves continuously with λ.
- **One loss price, divergent at finite λ.** c_miss(δ, λ) = min(δ·(m_arq − 1), 1 + λ). t_tail(δ) and w_bw(δ) price a miss at λ = ∞ and read no λ: one-sided (more repair than the machine needs at a finite λ), recorded in the ledger, each its own law change, paper first.
- **Open, not decided here.** Realtime's λ (owner, from the curve). Objects (perf, the native API) at λ = ∞ by hand-over kind (owner). The free-slot assumption under a backlog (gauged, not closed). Inner-TCP content, which λ cannot see (its σ_dlv stays 1); the Realtime stop row prices it. The model (`raptorpath-wasm`): its ρ give-up block becomes this law at T* before (c), with `resend_worth` moved to `raptorpath-core` and a `GOLDEN_CAPTURE=1` re-capture (`release/lambda-prereqs.md` §7).
- **Memory.** Per flow bucket one (sum, count) pair; per outstanding seq its flow terms (flow, packet count, summed fd-read stamp) in an arena pruned with the cumulative ack. The verdict set is pruned below the ack.
- **Retired debt:** none in (a). **New debt:** none: the law has no constant, clamp or mode switch; the ½ split in ô is existing debt (three-knobs Q18) that now decides at a finite λ.
