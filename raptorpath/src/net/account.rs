//! The sender's recovery account (ADR-0081, plan S4, option B).
//!
//! One identity per sender:
//!
//! ```text
//! S_sent = A + H + O
//! ```
//!
//! * `S_sent`: source seqs entered into the retransmit buffer;
//! * `A`: removed by the cumulative ack;
//! * `H`: given up by the delivery-price verdict (ADR-0098; 0 at λ = ∞);
//! * `O`: outstanding seqs, all within the gap server's reach (it serves the
//!   whole store).
//!
//! The `[ACCT]` line keeps the keys of the identity's older form (`E`,
//! `O_strand`, `bud`, `shed_slot`, the shed visits) as literal zeros, and
//! the verdict count as `shed_nack`, so logs and parsers
//! (`tests/common/loopback.rs`) read the same shape: the evicting window
//! clamp, the strand and the shed were the ρ < 1 seat, deleted by ADR-0098
//! (b).
//!
//! Compiled only under `any(debug_assertions, feature = "test-seams")`, so the
//! release binary is unchanged (proved by the binid `.text`/`.rodata` hash).
//! Every counter is measured at its own site, so the identity is a check and
//! not a definition.

use super::seq_ring::SeqRing;

/// The retransmit buffer the account reads.
pub(crate) type Buf = SeqRing<(u64, u32)>;

#[derive(Debug, Default, Clone)]
pub(crate) struct Account {
    /// `S_sent`.
    pub sent: u64,
    /// `A`.
    pub acked: u64,
    /// `H`: seqs removed by a delivery-price verdict (printed as `shed_nack`).
    pub shed_nack: u64,
    /// High-water mark of the buffer length, against `store_cap`.
    pub o_hwm: u64,
    /// The effective store cap in force when `o_hwm` last rose.
    pub cap_at_hwm: u64,
    /// The effective store cap at the last loop iteration.
    pub store_cap: u64,
    /// Execution witnesses: gap evaluations and the ones that excluded the
    /// whole gap.
    pub clamp_evals: u64,
    pub clamp_excl: u64,
    /// Tail-sweep fires, the ones whose gap produced zero sends, and how many
    /// consecutive sweeps found the same oldest un-acked seq (now / worst).
    pub sweeps: u64,
    /// Sweeps that sent nothing, for any reason (budget, cooldown, clamp).
    pub sweeps_nosend: u64,
    /// The stuck ones: nothing sent AND the clamp excluded a gap of the batch
    /// (the sweep re-targeted a seq the server cannot reach).
    pub inert_sweeps: u64,
    /// Clamp exclusions in the batch being served (reset per batch).
    pub batch_excl: u64,
    pub oldest_unchanged: u64,
    pub oldest_unchanged_max: u64,
    last_sweep_oldest: Option<u64>,
}

/// One reading of the account against the buffer.
#[derive(Debug, Clone, PartialEq)]
pub(crate) struct Reading {
    pub sent: u64,
    pub a: u64,
    pub h: u64,
    pub o_serv: u64,
}

impl Reading {
    pub fn closes(&self) -> bool {
        self.sent == self.a + self.h + self.o_serv
    }
}

impl Account {
    pub fn new() -> Self {
        Self::default()
    }

    /// A source seq entered the buffer.
    pub fn on_sent(&mut self, buf: &Buf) {
        self.sent += 1;
        if buf.len() as u64 > self.o_hwm {
            self.o_hwm = buf.len() as u64;
            self.cap_at_hwm = self.store_cap;
        }
    }

    /// Around the cumulative prune of the buffer: call `before`, prune, then
    /// `after` with the length before.
    pub fn prune_before(&self, buf: &Buf) -> usize {
        buf.len()
    }

    pub fn prune_after(&mut self, buf: &Buf, before: usize) {
        self.acked += (before - buf.len()) as u64;
    }

    /// A seq was given up by the delivery-price verdict and left the buffer.
    pub fn on_shed(&mut self) {
        self.shed_nack += 1;
    }

    /// A tail sweep fired with `oldest` the first un-acked seq.
    pub fn on_sweep(&mut self, oldest: u64) {
        self.sweeps += 1;
        if self.last_sweep_oldest == Some(oldest) {
            self.oldest_unchanged += 1;
        } else {
            self.oldest_unchanged = 0;
        }
        self.oldest_unchanged_max = self.oldest_unchanged_max.max(self.oldest_unchanged);
        self.last_sweep_oldest = Some(oldest);
    }

    /// A sweep batch was served; `sends` is what it produced. Inert = it sent
    /// nothing and the clamp excluded a gap of this batch.
    pub fn on_sweep_served(&mut self, sends: u64) {
        if sends == 0 {
            self.sweeps_nosend += 1;
            if self.batch_excl > 0 {
                self.inert_sweeps += 1;
            }
        }
    }

    /// A sweep batch was dropped before the gap loop (no repair budget).
    pub fn on_sweep_dropped(&mut self) {
        self.sweeps_nosend += 1;
    }

    pub fn read(&self, buf: &Buf) -> Reading {
        Reading {
            sent: self.sent,
            a: self.acked,
            h: self.shed_nack,
            o_serv: buf.len() as u64,
        }
    }

    /// The `[ACCT]` line. Parsed by `tests/common/loopback.rs`: keep the
    /// `key=value` shape.
    pub fn line(&self, buf: &Buf, fin: bool) -> String {
        let r = self.read(buf);
        format!(
            "[ACCT] reliable=1 S_sent={} A={} H={} E=0 O_serv={} O_strand=0 O_max={} closes={} \
             inert_sweeps={} sweeps_nosend={} sweeps={} oldest_unchanged={} oldest_unchanged_max={} \
             O_hwm={} cap_at_hwm={} store_cap={} bud=0.000000 shed_slot=0 shed_nack={} \
             shed_visit_slot=0 shed_visit_nack=0 clamp_evals={} clamp_excl={}{}",
            r.sent,
            r.a,
            r.h,
            r.o_serv,
            buf.last_key().unwrap_or(0),
            u8::from(r.closes()),
            self.inert_sweeps,
            self.sweeps_nosend,
            self.sweeps,
            self.oldest_unchanged,
            self.oldest_unchanged_max,
            self.o_hwm,
            self.cap_at_hwm,
            self.store_cap,
            self.shed_nack,
            self.clamp_evals,
            self.clamp_excl,
            if fin { " final=1" } else { "" },
        )
    }
}
