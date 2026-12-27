//! Harness model of the deleted evicting reorder buffer (ADR-0098); not engine
//! code. The engine's `ReorderBuffer` now never delivers past a hole. The
//! bench/gate/pipeline harnesses that measure the old timeout-and-evict
//! behaviour as a component use this copy so they keep measuring the same
//! thing. It is the BTreeMap reference implementation (`RefBuf`) of the old
//! buffer's differential test (commit 2e41ae81, `net/reorder.rs`), with its
//! `reliable` arm dropped.
#![allow(dead_code)]

use bytes::Bytes;
use std::collections::BTreeMap;
use std::time::{Duration, Instant};

type Out = Vec<(u64, Bytes, Instant)>;

pub struct EvictBuf {
    pending: BTreeMap<u64, (Bytes, Instant)>,
    next_deliver_seq: u64,
    timeout: Duration,
    max_buffered: usize,
}

impl EvictBuf {
    pub fn new(timeout_ms: u64, max_buffered: usize) -> Self {
        Self { pending: Default::default(), next_deliver_seq: 0, timeout: Duration::from_millis(timeout_ms), max_buffered }
    }

    pub fn push_with_time(&mut self, seq: u64, data: Bytes, now: Instant) -> Out {
        if seq < self.next_deliver_seq {
            return vec![(seq, data, now)];
        }
        self.pending.insert(seq, (data, now));
        if self.pending.len() > self.max_buffered {
            return self.force_drain_oldest();
        }
        self.drain_contiguous()
    }

    fn drain_contiguous(&mut self) -> Out {
        let mut result = Vec::new();
        while let Some((data, at)) = self.pending.remove(&self.next_deliver_seq) {
            result.push((self.next_deliver_seq, data, at));
            self.next_deliver_seq += 1;
        }
        result
    }

    pub fn drain_expired(&mut self, now: Instant) -> Out {
        let mut result = Vec::new();
        let max_expired = self
            .pending
            .iter()
            .filter(|(_, (_, at))| now.duration_since(*at) >= self.timeout)
            .map(|(&seq, _)| seq)
            .max();
        let Some(k) = max_expired else {
            return result;
        };
        let to_deliver: Vec<u64> = self.pending.range(..=k).map(|(&seq, _)| seq).collect();
        for seq in to_deliver {
            if let Some((data, at)) = self.pending.remove(&seq) {
                result.push((seq, data, at));
            }
        }
        self.next_deliver_seq = self.next_deliver_seq.max(k + 1);
        result.extend(self.drain_contiguous());
        result
    }

    fn force_drain_oldest(&mut self) -> Out {
        let mut result = Vec::new();
        while self.pending.len() > self.max_buffered / 2 {
            if let Some((&seq, _)) = self.pending.iter().next() {
                if let Some((data, at)) = self.pending.remove(&seq) {
                    result.push((seq, data, at));
                    if seq >= self.next_deliver_seq {
                        self.next_deliver_seq = seq + 1;
                    }
                }
            } else {
                break;
            }
        }
        result.extend(self.drain_contiguous());
        result
    }

    pub fn pending_count(&self) -> usize {
        self.pending.len()
    }

    pub fn next_deliver_seq(&self) -> u64 {
        self.next_deliver_seq
    }
}
