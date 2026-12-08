//! The session token and the exporter-bound proof (ADR-0085, decisions 1-3).
//!
//! The server draws a 128-bit token when it accepts the session's first path and returns it once. Every
//! later Handshake carries a proof, not the token:
//! `proof = HMAC-SHA256(token, exporter(label, direction || path_id, 32 B))` over the TLS exporter of the
//! connection the Handshake rides on (RFC 8446 section 7.5). A proof is bound to one connection's keys, so
//! it cannot be replayed into another. Compares are constant-time (`ring::hmac::verify`).

use std::sync::atomic::{AtomicU64, Ordering::Relaxed};

use parking_lot::Mutex;
use ring::hmac;

/// Handshake `session_token` and `rejoin_proof` are all-zero when unused.
pub const TOKEN_LEN: usize = 16;
pub const PROOF_LEN: usize = 32;
pub type Token = [u8; TOKEN_LEN];
pub type Proof = [u8; PROOF_LEN];

/// The TLS exporter label (ADR-0085 decision 2).
pub const EXPORTER_LABEL: &[u8] = b"raptorpath rejoin";

/// Which end's Handshake a proof belongs to: it is part of the exporter context, so the two directions'
/// proofs differ and one cannot be echoed back as the other.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Dir {
    ClientToServer = 0,
    ServerToClient = 1,
}

/// The exporter context: direction byte, then the path id (big-endian u32).
pub fn exporter_context(dir: Dir, path_id: u32) -> [u8; 5] {
    let mut c = [0u8; 5];
    c[0] = dir as u8;
    c[1..].copy_from_slice(&path_id.to_be_bytes());
    c
}

/// `HMAC-SHA256(token, exporter)`.
pub fn proof(token: &Token, exporter: &[u8; 32]) -> Proof {
    let tag = hmac::sign(&hmac::Key::new(hmac::HMAC_SHA256, token), exporter);
    let mut out = [0u8; PROOF_LEN];
    out.copy_from_slice(tag.as_ref());
    out
}

/// Constant-time check of a received proof.
pub fn verify(token: &Token, exporter: &[u8; 32], claimed: &Proof) -> bool {
    hmac::verify(&hmac::Key::new(hmac::HMAC_SHA256, token), exporter, claimed).is_ok()
}

/// The process's session: the token (empty until the first path's handshake) and the refusal count.
/// One per transport, shared by every path's owner. The token is never logged.
#[derive(Default)]
pub struct Session {
    token: Mutex<Option<Token>>,
    refused: AtomicU64,
    /// Server: each leg's name, the `path_id` its client announced at the leg's first join (owner-loop §3.5.1).
    names: Mutex<std::collections::BTreeMap<u32, u32>>,
    /// The symbol size the session's first path established (0 until then): a rejoin must announce it.
    size: std::sync::atomic::AtomicU16,
    /// Wakes the sender for a revived leg (`SenderCmd::Revive`), set once by the engine.
    revive: Mutex<Option<std::sync::Arc<dyn Fn(u32) + Send + Sync>>>,
    /// Records a verified Handshake read as an arrival (`path`, wall µs): the engine's `rx_seen_us` stamp.
    stamp: Mutex<Option<std::sync::Arc<dyn Fn(u32, u64) + Send + Sync>>>,
    /// The latest verified-read stamp per path, kept so a sink installed late (after the initial
    /// handshakes) still sees them.
    stamps: Mutex<std::collections::BTreeMap<u32, u64>>,
    /// A leg's current generation ended by PATH_REMOVED or SESSION_END (`PathEnded`): the engine drops the leg.
    ended: Mutex<Option<std::sync::Arc<dyn Fn(u32) + Send + Sync>>>,
}

impl Session {
    pub fn token(&self) -> Option<Token> {
        *self.token.lock()
    }

    /// Server, new session: draw a token and store it unless a session exists (`Err(())`: refuse; nothing
    /// is drawn then, so a flood of strangers consumes no randomness).
    pub fn establish_with(&self, draw: impl FnOnce() -> Token) -> Result<Token, ()> {
        let mut t = self.token.lock();
        if t.is_some() {
            return Err(());
        }
        let token = draw();
        *t = Some(token);
        Ok(token)
    }

    /// As `establish_with` for a token already in hand (tests that stand one session in for several servers).
    pub fn establish(&self, candidate: Token) -> Result<(), ()> {
        self.establish_with(|| candidate).map(|_| ())
    }

    /// Server: leg `leg` (its own index) is named `name` by its client.
    pub fn record_name(&self, leg: u32, name: u32) {
        self.names.lock().entry(leg).or_insert(name);
    }

    pub fn name_of(&self, leg: u32) -> Option<u32> {
        self.names.lock().get(&leg).copied()
    }

    /// Client: adopt the token the server returned. The first one stands.
    pub fn adopt(&self, token: Token) {
        self.token.lock().get_or_insert(token);
    }

    /// Server: undo [`Self::establish`] when the reply never went out.
    pub fn forget(&self, token: &Token) {
        let mut t = self.token.lock();
        if t.as_ref() == Some(token) {
            *t = None;
        }
    }

    pub fn set_size(&self, size: u16) {
        let _ = self.size.compare_exchange(0, size, Relaxed, Relaxed);
    }

    pub fn size(&self) -> u16 {
        self.size.load(Relaxed)
    }

    /// Install the engine's hooks and replay the stamps already taken.
    pub fn set_hooks(
        &self,
        stamp: std::sync::Arc<dyn Fn(u32, u64) + Send + Sync>,
        revive: std::sync::Arc<dyn Fn(u32) + Send + Sync>,
        ended: std::sync::Arc<dyn Fn(u32) + Send + Sync>,
    ) {
        *self.ended.lock() = Some(ended);
        for (p, us) in self.stamps.lock().iter() {
            stamp(*p, *us);
        }
        *self.stamp.lock() = Some(stamp);
        *self.revive.lock() = Some(revive);
    }

    pub fn path_ended(&self, path: u32) {
        if let Some(f) = self.ended.lock().as_ref() {
            f(path);
        }
    }

    /// A verified Handshake was read on `path` at wall `us`.
    pub fn stamp(&self, path: u32, us: u64) {
        self.stamps.lock().insert(path, us);
        if let Some(f) = self.stamp.lock().as_ref() {
            f(path, us);
        }
    }

    pub fn revive(&self, path: u32) {
        if let Some(f) = self.revive.lock().as_ref() {
            f(path);
        }
    }

    pub fn count_refusal(&self) {
        self.refused.fetch_add(1, Relaxed);
    }

    pub fn refused(&self) -> u64 {
        self.refused.load(Relaxed)
    }
}

/// A fresh token: the OS CSPRNG, or under an active simulation its own seeded stream (`clock::session_token`).
pub fn fresh_token() -> Token {
    crate::clock::session_token()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn h(s: &str) -> Vec<u8> {
        (0..s.len()).step_by(2).map(|i| u8::from_str_radix(&s[i..i + 2], 16).unwrap()).collect()
    }

    /// The proof is HMAC-SHA256 of the exporter keyed by the token: a vector computed with Python's
    /// `hmac` (token 1..=16, exporter 100..=131).
    #[test]
    fn proof_vector() {
        let token: Token = core::array::from_fn(|i| i as u8 + 1);
        let exporter: [u8; 32] = core::array::from_fn(|i| i as u8 + 100);
        let want = h("b42aae5eec6a67a3bcfb05747bff49ac395228f6e17eac3608a4cbfa3705980c");
        assert_eq!(proof(&token, &exporter).to_vec(), want);
        assert!(verify(&token, &exporter, &proof(&token, &exporter)));
    }

    #[test]
    fn verify_refuses_a_wrong_token_exporter_or_proof() {
        let token: Token = [7; 16];
        let ex: [u8; 32] = [9; 32];
        let p = proof(&token, &ex);
        assert!(!verify(&[8; 16], &ex, &p), "wrong token");
        assert!(!verify(&token, &[10; 32], &p), "another connection's exporter (a replay)");
        let mut bad = p;
        bad[31] ^= 1;
        assert!(!verify(&token, &ex, &bad), "flipped bit");
        assert!(!verify(&token, &ex, &[0; 32]), "zero proof");
    }

    /// The context separates the two directions and the paths.
    #[test]
    fn context_layout() {
        assert_eq!(exporter_context(Dir::ClientToServer, 0x0102_0304), [0, 1, 2, 3, 4]);
        assert_eq!(exporter_context(Dir::ServerToClient, 1), [1, 0, 0, 0, 1]);
    }

    #[test]
    fn session_keeps_the_first_token() {
        let s = Session::default();
        assert!(s.token().is_none());
        assert!(s.establish([1; 16]).is_ok());
        assert!(s.establish_with(|| panic!("no token is drawn while a session exists")).is_err(), "one session per process");
        assert_eq!(s.token(), Some([1; 16]));
        s.forget(&[2; 16]);
        assert_eq!(s.token(), Some([1; 16]), "forget only undoes its own token");
        s.forget(&[1; 16]);
        assert!(s.token().is_none());
        s.adopt([3; 16]);
        s.adopt([4; 16]);
        assert_eq!(s.token(), Some([3; 16]));
    }
}
