//! The sans-IO decision core (state machine in, verdicts out).
//!
//! Boundary (docs/derivations/shared-core-design.md, section 3):
//! - depends on `raptorpath-math` only; `gf256` arrives through math;
//! - std, no I/O: no clock reads, no env, no threads, no sockets, no async
//!   runtime, QUIC stack, logging or RNG crate, no statics or atomics. Time
//!   and random draws are arguments;
//! - no hint type: a protocol hint can only arrive as a delta number (the
//!   no-mode-switch invariant, CLAUDE.md);
//! - the caller owns every state struct; decisions return verdicts.
//!
//! Decisions move in from the engine one crossing at a time; each is a
//! zero-behaviour-change refactor on the engine side (CLAUDE.md scope
//! rules). `tests/deny_list.rs` enforces the boundary on this crate's source.
//!
//! - `giveup`: the delivery-price give-up law, the per-flow delay anchor and
//!   the verdict set and floor (paper §3.9, ADR-0098).

pub mod giveup;
