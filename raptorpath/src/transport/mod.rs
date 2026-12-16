//! Transport layer: QUIC-based multipath transport.
//!
//! Each path is a separate QUIC connection. Symbols are sent as
//! unreliable datagrams (QUIC DATAGRAM extension) for minimum overhead.
//! A control stream handles ACKs, loss reports, and path management.
//!
//! Threading Q1: each path's quinn connection lives in that path's I/O owner
//! (`io_owner`), the only code that calls quinn for the path.

mod bbr_rs;
#[cfg(test)]
mod cc_sim;
pub mod drop_log;
pub mod io_owner;
#[cfg(feature = "test-seams")]
mod l0_netem;
/// Release build: the L0 shim is absent. `L0Netem` is uninhabited, so every
/// `Option<Arc<L0Netem>>` is `None` and the callers take today's unshaped path.
#[cfg(not(feature = "test-seams"))]
mod l0_netem {
    use crate::scheduler::PathId;
    use std::sync::Arc;

    pub(super) enum L0Netem {}

    impl L0Netem {
        pub(super) fn from_env() -> Option<Arc<Self>> {
            None
        }
        pub(super) fn now_us(&self) -> u64 {
            match *self {}
        }
        pub(super) fn deadline(&self, _release_us: u64) -> std::time::Instant {
            match *self {}
        }
        pub(super) fn shape(&self, _path_id: PathId, _is_server: bool, _len: usize) -> Option<u64> {
            match *self {}
        }
        pub(super) fn released(&self, _path_id: PathId, _ok: bool) {
            match *self {}
        }
        pub(super) fn transit_stats(&self) -> (u64, u64, u64, u64, u64, usize) {
            match *self {}
        }
    }
}
mod protocol;
pub(crate) mod quic;
mod rcvbuf;
pub mod session;
pub(crate) mod wstamp;

pub use protocol::{
    serialize_data_compact, serialize_symbol_compact_in, ControlMessage, Handshake, SymbolBatch,
    WireMessage, COMPACT_DATA_TAG, PROTOCOL_VERSION, WIRE_MAGIC,
};
pub use io_owner::{InboundBatch, TxBatch};
pub use quic::{QuicTransport, QUIC_IDLE_TIMEOUT};
