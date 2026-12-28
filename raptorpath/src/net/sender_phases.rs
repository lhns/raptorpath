//! The window sender's phase functions: blocks of `run_window_sender`'s loop
//! body as ordinary functions, the `emit_source` pattern. The loop locals a
//! phase owns are the fields of that phase's state struct; the shared handles
//! and the resolve-once policy ride in a borrowed context struct. Each call
//! site sits exactly where its block runs in the loop.

use super::*;
use super::sender_policy::{SenderPolicy, STORE_BOOT_CAP};

/// The dynamic store-cap refresh's state: every loop local the refresh block
/// wrote. Other loop phases READ `dyn_store_cap` (the flow-control gate) and
/// the DIAG report reads the K_i gauges.
pub(crate) struct StoreCapState {
    /// Throttled cache of the dynamic cap (recomputed at
    /// most every 5 ms; the pipe/BDP move far slower than the select loop).
    pub dyn_store_cap: usize,
    pub dyn_cap_refresh_us: u64,
    /// `sf=` gauge print cadence. A standalone INFO line, not part of the
    /// [DIAG] assembly: the population it reports is the store-cap phase's own
    /// instrument.
    pub sf_print_us: u64,
}

impl StoreCapState {
    pub(crate) fn new(pol: &SenderPolicy) -> Self {
        Self {
            dyn_store_cap: STORE_BOOT_CAP.min(pol.store_max),
            dyn_cap_refresh_us: 0,
            sf_print_us: 0,
        }
    }
}

/// What the store-cap refresh borrows from `run_window_sender`.
pub(crate) struct StoreCapCtx<'a> {
    pub pol: &'a SenderPolicy,
    pub gates: &'a crate::gates::RuntimeGates,
    pub scheduler: &'a mut crate::scheduler::Scheduler,
    pub sumcap: &'a mut SumCapGauge,
    pub dcap: &'a mut DeltaCapGauge,
}

/// Plain-reliable delay-based window cap (paper §6), refreshed at
/// most every 5 ms.
pub(crate) fn refresh_store_cap(scs: &mut StoreCapState, ctx: StoreCapCtx<'_>) {
    let StoreCapCtx { pol, gates, scheduler, sumcap, dcap } = ctx;
    if pol.plain_dyn_cap {
        let dnow = now_us();
        if dnow.saturating_sub(scs.dyn_cap_refresh_us) >= 5_000 {
            scs.dyn_cap_refresh_us = dnow;
            // `sf=` readout every ~2 s under RWM_DIAG — the saturation-filter
            // population at the refresh instants: how often the placement
            // filter would have emptied the Σ (the `active_paths()` trap,
            // closed by plan 2b — the Σ now reads `channel_paths`).
            if gates.diag && dnow.saturating_sub(scs.sf_print_us) >= 2_000_000 {
                scs.sf_print_us = dnow;
                let (t, lv, ac, sh, ze) = store_cap_sf_gauge();
                info!(
                    ticks = t,
                    live_sum = lv,
                    active_sum = ac,
                    short_ticks = sh,
                    zero_ticks = ze,
                    "[SF] store-cap saturation filter: active_paths() vs live_paths() at the dyn-cap refresh"
                );
            }
            let (bdp, n_live): (f64, usize) = {
                let sched = &*scheduler;
                let live = sched.live_paths();
                let n = live.len().max(1);
                // The path set is the channel's membership
                // (`channel_paths` = `live_paths()`), the set `n_live` is
                // counted from: `active_paths()` (`available() > 0`) is
                // the placement filter, and a wire-bound sender is
                // cwnd-saturated by definition, so it would drop the paths
                // carrying the transfer (Σ = 0 → the boot-cap cliff).
                // The `[SF]` gauge still counts how often the placement
                // filter is short of membership at this refresh.
                let act = sched.active_paths();
                store_cap_sf_record(live.len(), act.len());
                let bdp = store_cap_pool_inputs(&sched);
                (bdp, n)
            };
            scs.dyn_store_cap = if let Some(cap) = pooled_store_cap(
                true,
                true,
                true,
                pol.delta_b,
                n_live,
                bdp,
                STORE_GAIN,
                pol.store_cap_floor,
                pol.store_path_pool,
            ) {
                // The shipped seat: every default dual cell's cap is
                // decided here. The count and value
                // multipliers are values inside one expression, not second
                // laws — see `pooled_store_cap`.
                sumcap.record(true, n_live, bdp, STORE_GAIN, cap);
                dcap.record(n_live, bdp, STORE_GAIN, cap);
                cap
            } else {
                // No term in the Σ (no live path, or every live anchor cold): the cap holds its last
                // value; the boot value is the initial condition only (paper §6.1, "No live path").
                // Falling back to it stepped the cap at the last leg's death.
                scs.dyn_store_cap
            };
        }
    }
}

/// What the NACK/gap repair loop (drain the receiver's gap reports and
/// answer each hole with a targeted retransmit or a coded repair, under
/// the cooldown, budget and recovery-suppression laws) borrows
/// from `run_window_sender`. `cell` fields are the loop's Copy scalars:
/// copied in at entry, written back at the single exit.
pub(crate) struct ServeGapsCtx<'a> {
    pub pol: &'a SenderPolicy,
    pub reliable: bool,
    pub now_repair_us: u64,
    pub cached_max_repairs: u64,
    pub scheduler: &'a mut crate::scheduler::Scheduler,
    pub fec_controller: &'a mut FecRateController,
    pub transport: &'a Arc<QuicTransport>,
    pub stats: &'a Arc<SharedStats>,
    pub batch_counter: &'a BatchCounter,
    pub mpd_pf_floor: &'a std::cell::Cell<u64>,
    pub mpd_pf_clock: &'a std::cell::Cell<u64>,
    pub mpd_pf_sum: &'a std::cell::Cell<u64>,
    pub nack_rx: &'a mut tokio::sync::mpsc::Receiver<GapBatch>,
    pub st: &'a mut SenderState,
    pub dg: &'a mut DiagState,
    pub rack_echo: &'a mut RackClockGauge,
    pub hold_echo: &'a mut HoldDownGauge,
    pub snap_echo: &'a mut SnapOrderGauge,
    pub mp_delivered: &'a mut std::collections::HashMap<u32, Vec<u64>>,
    pub pending_gaps: &'a mut Option<GapBatch>,
    pub cached_nack_budget: &'a mut u64,
    pub nack_repairs_this_period: &'a mut u64,
    pub mp_evid_folded: &'a mut EvidenceFolded,
}

/// The NACK/gap repair phase: drain the receiver's gap reports and answer
/// each hole under the cooldown, budget and suppression laws.
pub(crate) fn serve_gaps(ctx: ServeGapsCtx<'_>) {
    let ServeGapsCtx {
        pol,
        reliable,
        now_repair_us,
        cached_max_repairs,
        scheduler,
        fec_controller,
        transport,
        stats,
        batch_counter,
        mpd_pf_floor,
        mpd_pf_clock,
        mpd_pf_sum,
        nack_rx,
        st,
        dg,
        rack_echo,
        hold_echo,
        snap_echo,
        mp_delivered,
        pending_gaps,
        cached_nack_budget: cached_nack_budget_cell,
        nack_repairs_this_period: nack_repairs_this_period_cell,
        mp_evid_folded,
    } = ctx;
    let mut cached_nack_budget = *cached_nack_budget_cell;
    let mut nack_repairs_this_period = *nack_repairs_this_period_cell;
    loop {
        // A gap report is a state snapshot of the receiver's current holes
        // (frontier + inverted SACK), not a delta, so a queued backlog is
        // stale by construction and only the newest snapshot needs
        // processing. Under the mp law holes legitimately outlive their
        // reports (suppressed until a loss channel fires), so the gap-ack
        // cadence queues snapshots faster than they change; coalescing
        // removes that walk tax. With the gate off every report is
        // processed. "Newest" is the snapshot-order law's (paper §7.1,
        // `net/snapver.rs`): the batch of highest receiver version, not the
        // last to arrive, and every dequeued batch folds `V*`. The kept batch
        // keeps its `[FCAUSE]` cause tag.
        // Packet-threshold evidence (RFC 9002 §6.1.1 per path, paper §7.1):
        // every dequeued batch's SACK ranges are folded into D by
        // membership here, before the budget gate below and including the
        // batches coalescing discards: delivered facts are true in any
        // snapshot, and only the judging of holes is gated.
        let resent = &st.nack_retx_at;
        let path_map = &st.source_path_map;
        let Some(((gap_cause, ack_path, gaps, snap_v, _), coalesced)) =
            take_gap_batch(pending_gaps, nack_rx, pol.recov_mp, &mut st.snap_order, |b| {
                if pol.recov_mp {
                    mp_ingest_evidence(&b.4, path_map, |q| resent.contains_key(&q), mp_delivered, mp_evid_folded);
                }
            })
        else {
            break;
        };
        if pol.diag_on {
            dg.mpd_coalesced += coalesced;
        }
        if cached_max_repairs == 0 || cached_nack_budget == 0 {
            // Fully suppressed or budget exhausted — drain NACK queue
            dg.diag_gaps_dropped += 1; #[cfg(any(debug_assertions, feature = "test-seams"))] { if matches!(gap_cause, FireCause::Timer) { st.acct.on_sweep_dropped(); } }
            continue;
        }
        // Was this batch's snapshot older than the newest dequeued one?
        let snap_stale = st.snap_order.is_stale(snap_v);
        if pol.diag_on {
            snap_echo.on_report(ack_path, snap_stale);
        }

        // SRTT drives the per-seq retransmit cooldown and the age gate.
        // Multipath recovery additionally snapshots per-path smoothed clocks
        // (Copa srtt + estimator EWMA) for the per-flight hole law, and
        // the live path count (N = 1 ⇒ the law is inert).
        // Tuple is (copa/estimator srtt, estimator EWMA rtt).
        let mut mp_clocks: std::collections::HashMap<u32, (u64, u64)> =
            std::collections::HashMap::new();
        let mut mp_n_paths: usize = 1;
        let srtt_us = {
            let sched = &*scheduler;
            // The law's N and clock snapshot range over the channel's
            // membership (`recovery_clock_paths`): a cwnd-saturated path
            // (available() == 0) must not collapse the law to the N = 1
            // bypass mid-transfer.
            // (Iterators over the one set: no per-gap-batch `Vec`s.)
            if pol.recov_mp || pol.diag_on {
                mp_n_paths = recovery_clock_paths_iter(&sched).count();
                for (id, p) in recovery_clock_paths_iter(&sched) {
                    mp_clocks.insert(
                        id,
                        (
                            p.srtt().as_micros() as u64,
                            p.estimator.rtt().as_micros() as u64,
                        ),
                    );
                }
            }
            // The pooled clock reads the same set.
            pooled_recovery_srtt_iter(
                recovery_clock_paths_iter(&sched).map(|(_, p)| p.estimator.rtt().as_micros() as u64),
            )
        };
        // The per-seq retransmit cooldown, floored at the fixed floor.
        let retx_cooldown_us = retx_cooldown_us(srtt_us, NACK_RETX_COOLDOWN_FLOOR_US);
        // The per-flight law threshold for a path (falls back to the
        // pooled cooldown clock when the path has no snapshot).
        let mp_thr_of = |mp_clocks: &std::collections::HashMap<u32, (u64, u64)>,
                         p: u32|
         -> u64 {
            match mp_clocks.get(&p) {
                Some(&(srtt, ewma)) => {
                    // The kGranularity analog: the fixed cooldown floor.
                    let floor = NACK_RETX_COOLDOWN_FLOOR_US;
                    let (thr, floor_won) = mp_time_threshold_split(srtt, ewma, floor);
                    if pol.diag_on {
                        if floor_won {
                            mpd_pf_floor.set(mpd_pf_floor.get() + 1);
                        } else {
                            mpd_pf_clock.set(mpd_pf_clock.get() + 1);
                        }
                        mpd_pf_sum.set(mpd_pf_sum.get().saturating_add(floor));
                    }
                    thr
                }
                None => retx_cooldown_us,
            }
        };
        // The same 9/8 threshold as `mp_thr_of`, without its `pf=` counter
        // side effect: a read-only audit gauge may not move an existing
        // gauge's reading, and `mp_thr_of` bumps `mpd_pf_*` on every call.
        let mp_thr_pure = |mp_clocks: &std::collections::HashMap<u32, (u64, u64)>,
                           p: u32|
         -> u64 {
            match mp_clocks.get(&p) {
                Some(&(srtt, ewma)) => {
                    mp_time_threshold_split(srtt, ewma, NACK_RETX_COOLDOWN_FLOOR_US).0
                }
                None => retx_cooldown_us,
            }
        };
        // `max(srtt, ewma)/2` per path — the closure classifier's only
        // input, and the same half-RTT the age gate uses.
        let half_srtt_of = |p: u32| -> u64 {
            match mp_clocks.get(&p) {
                Some(&(srtt, ewma)) => srtt.max(ewma) / 2,
                None => srtt_us / 2,
            }
        };

        let (win_start, win_end) = st.encoder.window_span();
        let mut retransmitted: u64 = 0; #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.batch_excl = 0; }
        let mut nacked_count: u64 = 0;
        let mut gave_up_any = false;
        if pol.diag_on {
            dg.mpd_gap_reports += 1;
        }

        // The `[HOLD]` resolution signal. Every stamped hole
        // this report no longer lists, inside the span this report covers, is
        // one the receiver has — feed its outstanding time. Placed here,
        // before the loop below stamps this batch's own seqs, or every hole
        // would be resolved by the report that first announced it.
        // The snapshot-order law: a snapshot older than the newest dequeued
        // one is not judged by either loss channel, the shed or the `[HOLD]`
        // stamps (its delivered facts were still folded at the dequeue).
        let judged = judged_gaps(&st.snap_order, snap_v, &gaps);
        hold_echo.on_report(
            judged,
            now_repair_us,
            &st.shed_seqs,
            ack_path,
            &half_srtt_of,
        );
        'gaps: for &(gap_start, gap_end) in judged {
            // EVICT: only the coding window can serve a gap — older
            // seqs are gone. RETAIN: the sent-data store serves ANY
            // un-acked seq (targeted ARQ for holes that aged out of
            // the FEC horizon), so gaps are not clamped to the window.
            let (clamped_start, clamped_end) = gap_clamp!(
                reliable, gap_start, gap_end,
                win_start,
                win_end,
            ); #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.clamp_evals += 1; }
            if clamped_start > clamped_end { #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.clamp_excl += 1; st.acct.batch_excl += 1; } #[cfg(feature = "test-seams")] crate::test_seams::on_gap_clamped(gap_start, gap_end, win_start, win_end);
                continue;
            }
            nacked_count += clamped_end - clamped_start + 1;

            for seq in clamped_start..=clamped_end {
                if retransmitted >= cached_max_repairs || cached_nack_budget == 0 {
                    break 'gaps;
                }
                if pol.diag_on {
                    dg.mpd_gap_seqs += 1;
                }
                // Stamp the first report of this hole (paper §7.4). Placed at
                // the loop head so the origin is "when the sender was first
                // told", not "when the sender got as far as deciding" — a
                // hole suppressed by cooldown was still outstanding.
                // Also record the seq's live flight at its first report — the
                // last retransmit if any, else the original send — against
                // the RFC 9002 §6.1.2 threshold that would judge it. Read
                // before every suppression `continue`, so a hole the cooldown
                // or the shed skips is measured too.
                let ha_flight: Option<(u64, u32)> = st
                    .nack_retx_at
                    .get(&seq)
                    .map(|&(t, p, _)| (t, p))
                    .or_else(|| {
                        st.retransmit_buffer.get(&seq).map(|&(t, p)| (t, p))
                    });
                #[cfg(feature = "test-seams")]
                crate::test_seams::on_hole_reported(seq);
                hold_echo.on_reported(
                    seq,
                    st.source_path_map.get(&seq).copied().unwrap_or(st.last_source_path),
                    now_repair_us,
                    matches!(gap_cause, FireCause::GapData | FireCause::GapRefresh),
                    ha_flight.map(|(t, p)| {
                        (
                            now_repair_us.saturating_sub(t),
                            mp_thr_pure(&mp_clocks, p),
                        )
                    }),
                );
                // A seq the delivery-price verdict gave up (ADR-0098) is never
                // served again. At every ρ: not inside the shed's guard.
                if st.verdicts.contains(seq) {
                    continue;
                }
                // δ-honest shed (paper §5.6): a hole already shed is never
                // served again (the receiver's own δ-horizon passes it); a
                // past-deadline hole is shed within the ρ budget — a
                // retransmit fired at age > D(δ) lands after the receiver's
                // give-up, pure waste that serializes the stream.
                // Budget-refused holes fall through to ARQ (serialize: ρ
                // wins).
                if pol.shed_on {
                    if st.shed_seqs.contains(&seq) {
                        continue;
                    }
                    if let Some(&(send_time_us, _)) = st.retransmit_buffer.get(&seq) {
                        let age = now_repair_us.saturating_sub(send_time_us); #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.shed_visit_nack += 1; }
                        if shed_allowed(
                            age,
                            st.shed_deadline_us_live,
                            st.shed_total,
                            stats.fec.total_source_symbols.load(Ordering::Relaxed),
                            st.shed_budget_frac,
                        ) {
                            st.retransmit_buffer.remove(&seq);
                            st.nack_retx_at.remove(&seq); #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.on_shed(false); }
                            st.shed_seqs.insert(seq);
                            st.shed_total += 1;
                            st.shed_nack += 1;
                            #[cfg(feature = "test-seams")]
                            crate::test_seams::on_shed(seq, age, st.shed_deadline_us_live);
                            continue;
                        }
                        if st.shed_deadline_us_live > 0 && age > st.shed_deadline_us_live {
                            st.shed_denied += 1;
                            #[cfg(feature = "test-seams")]
                            crate::test_seams::on_denied(seq);
                        }
                    }
                }
                // Per-seq cooldown (pooled SRTT since the last resend): read
                // by the N = 1 arms only. The per-path law judges a resend
                // by its live flight like an original (paper §7.1); the
                // N = 1 arms keeping it is ledger C04 debt.
                let cooling = st.nack_retx_at.get(&seq).is_some_and(|&(last, _, _)| {
                    !cooldown_elapsed(now_repair_us, last, retx_cooldown_us)
                });
                // The seq's live flight: the last retransmit if any (it
                // inherits the in-flight clock of its own path), else the
                // original send; with m_f, the highest source seq emitted
                // when it left (an original's is its own seq, paper §7.1).
                let live: Option<(u64, u32, u64)> = st.nack_retx_at
                    .get(&seq)
                    .copied()
                    .or_else(|| {
                        st.retransmit_buffer.get(&seq).map(|&(t, p)| (t, p, seq))
                    });
                let mp_flight: Option<(u64, u32)> = live.map(|(t, p, _)| (t, p));
                // Which channel let this seq through (`[SNAPV]` split).
                let mut fired_by_pt = false;
                if pol.recov_mp && mp_n_paths > 1 {
                    // The skew-aware hole law (ADR-0059) — RFC 9002 loss detection
                    // generalized per path, BOTH channels:
                    //  §6.1.1 packet threshold (fast, honest): the live
                    //   flight on path j is lost once ≥3 path-j source
                    //   seqs above its m_f (sent after it) are delivered
                    //   (same-path FIFO evidence — scheduler-created
                    //   cross-path gaps cannot trigger it). Originals and
                    //   resends alike.
                    //  §6.1.2 time threshold (safety net): a gap whose
                    //   LIVE flight is younger than 9/8× its own path's
                    //   smoothed RTT is a gap the scheduler created,
                    //   not a hole. Suppression-only; the receiver's
                    //   hole-refresh re-advertises until a channel
                    //   fires, so real holes still recover.
                    let time_ripe = match mp_flight {
                        Some((t, p)) => mp_hole_ripe(
                            mp_n_paths,
                            now_repair_us,
                            Some(t),
                            mp_thr_of(&mp_clocks, p),
                        ),
                        None => true,
                    };
                    let fast = !time_ripe
                        && live.is_some_and(|(_, p, m)| mp_packet_threshold_fires(m, Some(p), mp_delivered));
                    #[cfg(feature = "test-seams")]
                    crate::test_seams::on_judged(seq, time_ripe, fast, st.nack_retx_at.contains_key(&seq), mp_flight.map_or(0, |(_, p)| mp_thr_pure(&mp_clocks, p)));
                    if !time_ripe && !fast {
                        if pol.diag_on {
                            dg.mpd_supp_law += 1;
                        }
                        continue;
                    }
                    if fast && pol.diag_on {
                        dg.mpd_fired_fast += 1;
                        if st.nack_retx_at.contains_key(&seq) {
                            dg.mpd_fast_resend += 1;
                        }
                    }
                    fired_by_pt = fast;
                } else {
                    if cooling {
                        if pol.diag_on {
                            dg.mpd_supp_cool += 1;
                        }
                        continue;
                    }
                    // Age gate: cross-path/jitter skew can report a seq that
                    // is merely late, not lost — only repair symbols old
                    // enough that an in-flight copy would already have been
                    // sacked.
                    if let Some(&(send_time_us, _)) = st.retransmit_buffer.get(&seq) {
                        if !legacy_age_ripe(now_repair_us, send_time_us, srtt_us) {
                            if pol.diag_on {
                                dg.mpd_supp_age += 1;
                            }
                            continue;
                        }
                    }
                }
                // Cross-path: avoid the path that originally carried this
                // symbol. On the reliable seat the targeted retransmit is
                // placed by the law with a ρ_fate penalty on the original
                // path (paper §5.7) — the continuous form of
                // select_repair_path_avoiding.
                let original_path = st.source_path_map.get(&seq).copied().unwrap_or(st.last_source_path);
                let nack_path = {
                    let sched = &*scheduler;
                    if reliable {
                        sched.place_symbol(true, &[original_path]).unwrap_or(st.last_source_path)
                    } else {
                        select_repair_path_avoiding(&sched, original_path, st.last_source_path)
                    }
                };

                // The delivery-price verdict (paper §3.9, ADR-0098): after the
                // live flight was judged lost by its own path's test and the
                // resend path is picked. G(s) < 0 gives the seq up; at λ = ∞
                // μ = 0 and nothing is, by arithmetic. No shares (every first
                // send records them; they are pruned on the cumulative ack, as
                // the store is) means a gap entry the ack has already passed:
                // empty terms, G = 0, resend; at ρ = 1 the store then skips it.
                st.seq_shares.get_into(seq, &mut st.gu_shares);
                let o_hat_nack = scheduler.path(nack_path).and_then(|p| {
                    giveup::one_way_us(
                        p.srtt_measured().map(|d| d.as_micros() as u64),
                        p.min_rtt().map(|d| d.as_micros() as u64),
                    )
                });
                st.flow_delay.terms(&st.gu_shares, now_repair_us, o_hat_nack, &mut st.gu_terms);
                let gave_up = giveup::give_up(pol.mu_delivery, pol.delta_price, &st.gu_terms);
                if pol.diag_on && st.gu_shares.is_empty() {
                    // Not a verdict on a resend (a seq the ack passed): its own
                    // tag, so `[GIVEUP-L]` counts only seqs with flow terms.
                    crate::readout!("[GIVEUP-NS] seq={seq} p1={original_path} p2={nack_path}");
                } else if pol.diag_on {
                    let (mut kw, mut dsum, mut kb, mut bsum) = (0.0, 0.0, 0.0, 0.0);
                    for t in &st.gu_terms {
                        kw += t.k;
                        dsum += t.k * t.d;
                        if t.n > 0.0 {
                            kb += t.k;
                            bsum += t.k * t.dbar;
                        }
                    }
                    crate::readout!(
                        "[GIVEUP-L] seq={seq} lstar={} p1={original_path} p2={nack_path} d_us={} dbar_us={} k={kw} gave_up={}",
                        giveup::lambda_star(pol.delta_price, &st.gu_terms),
                        dsum / kw,
                        if kb > 0.0 { bsum / kb } else { f64::NAN },
                        gave_up as u8
                    );
                }
                if gave_up {
                    st.verdicts.insert(seq);
                    st.retransmit_buffer.remove(&seq);
                    st.nack_retx_at.remove(&seq); #[cfg(any(debug_assertions, feature = "test-seams"))] { st.acct.on_shed(false); }
                    st.gu.get_mut().on_giveup(&st.gu_shares);
                    gave_up_any = true;
                    #[cfg(feature = "test-seams")]
                    {
                        let (path, age, thr) = mp_flight.map_or((u32::MAX, 0, 0), |(t, p)| {
                            (p, now_repair_us.saturating_sub(t), mp_thr_pure(&mp_clocks, p))
                        });
                        crate::test_seams::on_giveup(
                            seq,
                            now_repair_us,
                            path,
                            age,
                            thr,
                            fired_by_pt,
                            giveup::resend_margin(pol.mu_delivery, pol.delta_price, &st.gu_terms),
                        );
                    }
                    continue;
                }

                // Exact source retransmission first — reliable mode
                // serves from the sent-data store (survives window
                // eviction; a stale gap for an already-acked seq has
                // nothing to serve and is skipped) — else fall back
                // to the encoder window, then to a fungible repair.
                let sym = if reliable {
                    match st.sent_store.get(&seq) {
                        Some(s) => s.clone(),
                        // Not in the store ⇒ already acked (removal is
                        // by ack only): the receiver has it; skip.
                        None => {
                            if pol.diag_on {
                                dg.mpd_stale += 1;
                            }
                            continue;
                        }
                    }
                } else {
                    st.encoder.get_source(seq).unwrap_or_else(|| st.encoder.generate_repair())
                };

                // `[HOLD]` counts the fire after every other suppression
                // `continue`, so its `evals` matches `[FCAUSE] n`.
                //
                // `[FCAUSE]` then classifies this fire by the producer of the
                // gap batch that drove it. It sits outside the `mp_flight`
                // guard that `record_fire` sits inside, so `[FCAUSE] n` can
                // exceed `[RACK] fired`; the difference is printed as
                // `unattr=`.
                //
                // False-alarm validation (paper §7.1), fed on every arm
                // (ungated by RWM_DIAG): a fire whose target flight is
                // younger than its own per-path law threshold is data that was
                // going to arrive anyway — the spurious-by-law class, the
                // measurable stand-in for RACK's DSACK-detected spurious
                // recovery, scored against RFC 8985 §6.2.4's budget.
                //
                // DIAG attribution below: live-flight age vs the per-path law
                // threshold (young = the law would have suppressed it),
                // per-flight-path and per-retx-path emission counts.
                hold_echo.on_fire(seq);
                if pol.diag_on {
                    snap_echo.on_fire(ack_path, snap_stale, fired_by_pt);
                }
                rack_echo.record_fire_cause(gap_cause);
                if let Some((t, p)) = mp_flight {
                    let age = now_repair_us.saturating_sub(t);
                    rack_echo.record_fire(age < mp_thr_of(&mp_clocks, p));
                }
                if pol.diag_on {
                    if let Some((t, p)) = mp_flight {
                        let age = now_repair_us.saturating_sub(t);
                        let thr = mp_thr_of(&mp_clocks, p);
                        if age < thr {
                            dg.mpd_fired_young += 1;
                        } else {
                            dg.mpd_fired_ripe += 1;
                        }
                        dg.mpd_age_ms_sum += age as f64 / 1000.0;
                        *dg.mpd_fired_flight.entry(p).or_insert(0) += 1;
                    } else {
                        dg.mpd_fired_ripe += 1;
                    }
                    *dg.mpd_fired_on.entry(nack_path).or_insert(0) += 1;
                    // Retransmit attributed to the seq's original placement
                    // path (slow-placed symbols re-served on the fast path).
                    *dg.c8c_retx_orig.entry(original_path).or_insert(0) += 1;
                }

                let seqs = batch_counter.next_charged(&mut *scheduler, nack_path);
                let batch = SymbolBatch::new(vec![sym], now_us(), seqs, nack_path);
                st.tx.mark(crate::transport::io_owner::SendKind::Resend);
                let sent = match transport.send_symbols(&mut st.tx, nack_path, batch) {
                    Ok(()) => true,
                    Err(e) => {
                        warn!(nack_path, ?e, "failed to send NACK retransmission");
                        false
                    }
                };
                debug!(seq, nack_path, "SACK-gap retransmit");
                // Charged to in_flight with its sequence (`next_charged`
                // above; ledger E15). It cannot deadlock recovery: this site reads neither
                // `available()` nor `cwnd_full`; it is budgeted by
                // `cached_nack_budget`. `symbols_sent` is not incremented
                // here (nor at the margin below): it feeds t_sym's send-rate
                // estimate, a separate change (inflight-count.md §6).
                // The retransmit inherits the in-flight state: the next
                // hole decision for this seq clocks THIS flight on ITS
                // path (closes the re-NACK-while-flying feedback).
                st.nack_retx_at.insert(seq, (now_repair_us, nack_path, flight_order(&st.source_path_map, seq)));
                #[cfg(feature = "test-seams")]
                crate::test_seams::on_flight(seq, nack_path);
                // A copy of this seq has reached the wire. Stamped here and
                // nowhere else, so the classifier's "was a retransmit ever
                // emitted" is answered by the emission itself.
                hold_echo.on_retx(seq, now_repair_us, nack_path);
                stats.fec.record_correction(CorrectionKind::SourceCopy, sent);
                nack_repairs_this_period += 1;
                cached_nack_budget = cached_nack_budget.saturating_sub(1);
                dg.diag_retx += 1;
                retransmitted += 1;
            }
        }

        // A give-up may advance the floor without an ack (ADR-0098).
        if gave_up_any {
            floor_service(st, &*scheduler, transport, now_repair_us, false);
        }

        // Repair margin: extra repairs proportional to loss rate
        if retransmitted > 0 {
            let current_loss = {
                let sched = &*scheduler;
                recovery_clock_paths_iter(&sched)
                    .map(|(_, p)| p.estimator.loss_rate())
                    .fold(0.0f64, f64::max)
            };
            let margin = (retransmitted as f64 * current_loss).ceil() as u64;
            // Place the extra repair margin by the law (paper §5.7): fungible
            // repairs cover the whole window → fate over the window's source
            // paths. Single path ⇒ that path.
            let margin_path = {
                let sched = &*scheduler;
                if reliable {
                    window_source_paths_into(
                        &*st.encoder,
                        &st.source_path_map,
                        &mut st.covered_scratch,
                    );
                    sched.place_symbol(true, &st.covered_scratch).unwrap_or(st.last_source_path)
                } else {
                    select_repair_path(&sched, st.last_source_path)
                }
            };
            for _ in 0..margin {
                if st.encoder.window_size() == 0 {
                    break;
                }
                let repair_sym = st.encoder.generate_repair();
                let seqs = batch_counter.next_charged(&mut *scheduler, margin_path);
                let batch = SymbolBatch::new(vec![repair_sym], now_us(), seqs, margin_path);
                let sent = match transport.send_symbols(&mut st.tx, margin_path, batch) {
                    Ok(()) => true,
                    Err(e) => {
                        warn!(margin_path, ?e, "failed to send NACK repair margin");
                        false
                    }
                };
                stats.fec.record_correction(CorrectionKind::Coded, sent);
                nack_repairs_this_period += 1;
                cached_nack_budget = cached_nack_budget.saturating_sub(1);
            }
        }

        // Reduce repair_debt — NACK'd symbols are handled reactively now
        // The cadenced rate (Stage 1c; evaluated only on a cache miss).
        let repair_rate = super::emit_source::cadenced_repair_rate(
            &mut st.rate_cache,
            fec_controller,
            scheduler,
            st.encoder.window_size(),
            now_us(),
        );
        let debt_reduction = nacked_count as f64 * repair_rate; #[cfg(any(debug_assertions, feature = "test-seams"))] { if matches!(gap_cause, FireCause::Timer) { st.acct.on_sweep_served(retransmitted); } }
        st.repair_debt = (st.repair_debt - debt_reduction).max(0.0);
    }
    *cached_nack_budget_cell = cached_nack_budget;
    *nack_repairs_this_period_cell = nack_repairs_this_period;
}

/// What the cumulative-ack advance (slide the encoder window, release the
/// retention store and the per-seq ledgers, feed the rate controller and
/// the request books) borrows from `run_window_sender`. `cell`
/// fields are the loop's Copy scalars: copied in at entry, written back at
/// the single exit.
pub(crate) struct AckAdvanceCtx<'a> {
    pub pol: &'a SenderPolicy,
    /// The peer's cumulative point, wire v9 count form: every seq below it
    /// is delivered; 0 = nothing delivered.
    pub next_expected: u64,
    pub reliable: bool,
    pub scheduler: &'a mut crate::scheduler::Scheduler,
    pub fec_controller: &'a mut FecRateController,
    pub mp_delivered: &'a mut std::collections::HashMap<u32, Vec<u64>>,
    pub mp_evid_folded: &'a mut EvidenceFolded,
    pub st: &'a mut SenderState,
    pub dg: &'a mut DiagState,
    pub hold_echo: &'a mut HoldDownGauge,
    pub req_want: &'a mut BTreeMap<u64, (u16, u64)>,
    pub req_emitted: &'a mut std::collections::HashMap<u64, u64>,
    pub req_at_report: &'a mut std::collections::HashMap<u64, u64>,
    pub sack_released: &'a mut BTreeSet<u64>,
    pub sack_memo: &'a mut SackMemo,
    /// The last `next_expected` this phase processed (count form, 0 at start).
    pub prev_ack: &'a mut u64,
    pub c8c_last_ack_adv_us: &'a mut u64,
    pub nack_repairs_this_period: &'a mut u64,
}

/// The newly acked span of one cumulative advance, wire v9 count form:
/// `Some((first, last))` inclusive when `next_expected` moved past
/// `prev_next`, i.e. seqs `prev_next ..= next_expected − 1` were delivered;
/// `None` otherwise. A first ack of `next_expected = 1` (only seq 0
/// delivered) is `Some((0, 0))` -- v8's `received_up_to = 0` could not be
/// told apart from "nothing delivered", so seq 0 was never acked or pruned.
pub(crate) fn cumulative_advance(prev_next: u64, next_expected: u64) -> Option<(u64, u64)> {
    (next_expected > prev_next).then(|| (prev_next, next_expected - 1))
}

/// The cumulative-ack advance phase.
pub(crate) fn on_ack_advance(ctx: AckAdvanceCtx<'_>) {
    let AckAdvanceCtx {
        pol,
        next_expected,
        reliable,
        scheduler,
        fec_controller,
        mp_delivered,
        mp_evid_folded,
        st,
        dg,
        hold_echo,
        req_want,
        req_emitted,
        req_at_report,
        mut sack_released,
        sack_memo,
        prev_ack: prev_ack_cell,
        c8c_last_ack_adv_us: c8c_last_ack_adv_us_cell,
        nack_repairs_this_period: nack_repairs_this_period_cell,
    } = ctx;
    let mut prev_ack = *prev_ack_cell;
    let mut c8c_last_ack_adv_us = *c8c_last_ack_adv_us_cell;
    let mut nack_repairs_this_period = *nack_repairs_this_period_cell;
    if let Some((first_acked, ack)) = cumulative_advance(prev_ack, next_expected) { #[cfg(any(debug_assertions, feature = "test-seams"))] { let (ws, _) = st.encoder.window_span(); st.acct.note_window(ws, st.shed_budget_frac); }
        // `ack` is the highest newly delivered seq (inclusive) -- the v8
        // meaning every prune below is written against: `split_off(&(ack +
        // 1))` = `split_off(&next_expected)`.
        //
        // DIAG: attribute the just-ended frontier stall (time since the
        // previous cumulative advance, ≥ 5 ms) to the original placement path
        // of the hole that was blocking (seq = `first_acked`, the old
        // cumulative point) — read before the cleanup below prunes
        // source_path_map to ack+1.
        if pol.diag_on {
            let nowa = now_us();
            if c8c_last_ack_adv_us > 0 {
                let dt_us = nowa.saturating_sub(c8c_last_ack_adv_us);
                if dt_us >= 5_000 {
                    if let Some(&owner) = st.source_path_map.get(&first_acked) {
                        *dg.c8c_stall_ms.entry(owner).or_insert(0) += dt_us / 1000;
                        *dg.c8c_stall_n.entry(owner).or_insert(0) += 1;
                    }
                }
            }
            c8c_last_ack_adv_us = nowa;
        }
        // Reduce repair_debt proportionally — ACK'd symbols no longer need proactive coverage
        let newly_acked = next_expected - prev_ack;
        // Compute the repair rate and the derived window target (paper §4.8)
        // from the worst (highest-loss) channel path.
        let derived_window = {
            let ctrl = &mut *fec_controller;
            let sched = &*scheduler;
            let path_est = worst_eps_estimator(&sched);
            // χ, the completion exposure (paper §4.6), is 0 here: the tunnel is an
            // endless stream and no driver knows `T_rem`, so the Bulk-end glide never
            // runs. The object-aware feed (`RWM_COMPLETION_EXPOSURE`, perf only) is
            // archived at tag `archive/RWM_COMPLETION_EXPOSURE`; the term stays in the
            // paper and in `raptorpath_math::completion_exposure`.
            path_est.and_then(|est| ctrl.derive_window(est))
        };
        // The cadenced rate (Stage 1c): read after χ is published above, and
        // evaluated only on a cache miss.
        let repair_rate = super::emit_source::cadenced_repair_rate(
            &mut st.rate_cache,
            fec_controller,
            scheduler,
            st.encoder.window_size(),
            now_us(),
        );
        let debt_reduction = newly_acked as f64 * repair_rate;
        st.repair_debt = (st.repair_debt - debt_reduction).max(0.0);

        // Keep the encoder window at the derived W* (paper §4.8), bounded by
        // the sender's hard ceiling; fall back to win_cap/2 when the
        // estimator has no throughput/RTT sample yet (cold start).
        let keep_behind = derived_window
            .map(|w| w.clamp(16, pol.win_cap))
            .unwrap_or(pol.win_cap / 2) as u64;
        st.encoder.advance(ack.saturating_sub(keep_behind));

        // The request bookkeeping's own prune (paper §7.6). A span anchor at or below the
        // cumulative ack is delivered — the receiver will never ask about it
        // again — so its want, its emission count and its in-flight baseline
        // are dead. Without this the three maps grow with the transfer rather
        // than with the outstanding window, because a report's anchor is the
        // receiver's first missing seq. Empty (and free) on a disarmed run.
        if !req_want.is_empty() || !req_emitted.is_empty() {
            req_want.retain(|&a, _| a > ack);
            req_emitted.retain(|&a, _| a > ack);
            req_at_report.retain(|&a, _| a > ack);
        }

        // Reset budget period counters on significant window advancement
        if newly_acked >= 10 {
            nack_repairs_this_period = 0;
            st.source_symbols_this_period = 0;
        }

        // Clean up source_path_map and retransmit buffer for ACKed/evicted
        // sequences. Reliable mode keeps path attribution for everything
        // still in the store (aged holes retransmit cross-path too).
        let (win_start, _) = st.encoder.window_span();
        let path_map_floor = if reliable { ack + 1 } else { win_start };
        st.source_path_map.prune_below(path_map_floor); #[cfg(any(debug_assertions, feature = "test-seams"))] let acct_before = st.acct.prune_before(&st.retransmit_buffer, ack);
        // Remove ACKed symbols from retransmit buffer (all seqs <= ack)
        st.retransmit_buffer.prune_below(ack + 1); #[cfg(any(debug_assertions, feature = "test-seams"))] st.acct.prune_after(&st.retransmit_buffer, acct_before);
        st.seq_shares.prune_below(ack + 1);
        // δ-honest shed set: pruned on the same cumulative twin (the
        // receiver's frontier passing a shed seq closes its story).
        if !st.shed_seqs.is_empty() {
            st.shed_seqs = st.shed_seqs.split_off(&(ack + 1));
        }
        // The sent-data store is drained by acks only — this is the whole
        // retention contract.
        st.sent_store.prune_below(ack + 1);
        // SACK-clocked store release: the released-mark set prunes on the same
        // cumulative twin — at/below the frontier the slot is fully freed
        // (payload dropped above, mark dropped here); the subset-of-sent_store
        // invariant is preserved. No-op when off.
        if !sack_released.is_empty() {
            sack_release_prune(&mut sack_released, next_expected);
        }
        // The memo of processed ranges prunes at the same point.
        sack_memo.prune(next_expected);
        // Cumulative release of the per-path accounts (the split_off twin;
        // seqs already SACK-released are gone from the account map, so no
        // double-release).
        if pol.percap_track {
            percap_release_cumulative(&mut st.percap_acct, &mut st.percap_out, next_expected);
        }
        // `[HOLD]`: drop the stamped holes the frontier has
        // passed. Prune only — the gauge is fed off the receiver's own gap
        // report (`on_report`), never off the cumulative frontier, because the
        // frontier cannot pass a hole until every earlier hole is filled and
        // that sample is head-of-line lag rather than this hole's resolution.
        hold_echo.on_retired(ack);
        // Drop NACK-retransmit cooldown entries for delivered seqs.
        st.nack_retx_at.retain(|&seq, _| seq > ack);
        // Drop packet-threshold evidence the frontier passed (counts are only
        // ever taken above a live gap, and gaps are above the frontier).
        if pol.recov_mp {
            mp_evidence_prune(ack, mp_delivered, mp_evid_folded);
        }
        // Reset taper offset on window advancement (new correction cycle)
        st.taper_offset = 0;

        prev_ack = next_expected;
    }
    *prev_ack_cell = prev_ack;
    *c8c_last_ack_adv_us_cell = c8c_last_ack_adv_us;
    *nack_repairs_this_period_cell = nack_repairs_this_period;
}

/// The floor's sender side (ADR-0098 decision 4): send `WindowFloor { floor }` on every channel path when F_w
/// advanced past the last one sent, else, when `repeat_due` (an ack arrived below it, or the tail timer fired),
/// repeat it while it is owed. A floor is ~20 B; one send per call.
pub(crate) fn floor_service(
    st: &mut SenderState,
    scheduler: &crate::scheduler::Scheduler,
    transport: &Arc<QuicTransport>,
    now_us: u64,
    repeat_due: bool,
) {
    let lo = st.verdicts.sent().max(st.verdicts.a_rx());
    let (floor, repeat) = if let Some(f) = st.verdicts.advance() {
        // The given-up seqs this floor passes, per flow, for the gauge.
        for seq in st.verdicts.range(lo, f) {
            st.seq_shares.get_into(seq, &mut st.gu_shares);
            st.gu.get_mut().on_passed(&st.gu_shares);
        }
        (f, false)
    } else if repeat_due {
        match st.verdicts.repeat() {
            Some(f) => (f, true),
            None => return,
        }
    } else {
        return;
    };
    for pid in control_broadcast_paths(scheduler) {
        let _ = transport.send_control_datagram(&mut st.tx, pid, ControlMessage::WindowFloor { floor });
    }
    st.floor_sent_us = now_us;
    st.gu.get_mut().on_floor(repeat);
    #[cfg(feature = "test-seams")]
    crate::test_seams::on_floor_tx(floor, now_us, repeat);
}

/// The gap clamp (EVICT: only the coding window can serve a gap; RETAIN: the
/// store serves any un-acked seq). A macro, not a function, so the release
/// code generation of `serve_gaps` is exactly the inline `if` it replaced (a
/// function moved `.text`, binid run 44725880856). The recovery account reads
/// its clamp bound through it (`account::clamp_lo`), so it and the server
/// cannot disagree.
macro_rules! gap_clamp {
    ($reliable:expr, $gap_start:expr, $gap_end:expr, $win_start:expr, $win_end:expr $(,)?) => {
        if $reliable {
            ($gap_start, $gap_end)
        } else {
            ($gap_start.max($win_start), $gap_end.min($win_end))
        }
    };
}
pub(crate) use gap_clamp;
