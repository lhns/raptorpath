//! FEC encoding/decoding for the one (sliding-window) pipeline.
//!
//! The code is RLC — random linear combinations over GF(2^8), near-MDS,
//! truly rateless (RFC 8681) — behind [`WindowEncoder`]/[`WindowDecoder`]:
//! the unified decoder over both the sliding-window and the generation wire
//! (the legacy per-wire decoders and the generation encoder survive as
//! `cfg(test)` oracles). The block-only codecs (RaptorQ, Reed-Solomon,
//! block RLC) were removed with the block pipeline (ADR-0069).

mod traits;
pub(crate) mod gf256;
pub(crate) mod window_traits;
pub(crate) mod rlc_window;
pub(crate) mod generation;
pub(crate) mod unified;
#[cfg(test)]
mod prune_contract_tests;

pub use traits::{EncodingParams, FecBackend, WireSymbol};
pub use window_traits::{WindowEncoder, WindowDecoder};
pub use rlc_window::RlcWindowEncoder;
// The generation codec (encoder and decoders) is a test oracle: the generation
// stack is deleted from the engine (code kept at tag `archive/generation-seat`),
// and the unified decoder's aligned-wire differential still reads it. The legacy
// decoders (replaced by `UnifiedDecoder`, ADR-0064) are test oracles too.
#[cfg(test)]
pub use generation::GenerationEncoder;
#[cfg(test)]
pub use rlc_window::RlcWindowDecoder;
#[cfg(test)]
pub use generation::GenerationDecoder;
pub use unified::UnifiedDecoder;
#[cfg(test)]
#[doc(hidden)]
pub use generation::reference;
