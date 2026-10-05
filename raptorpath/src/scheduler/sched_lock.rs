//! The scheduler's cell, owned by the logic actor, with the lock-order
//! witness (threading P1, D2; P2a).
//!
//! **Ownership (P2a).** The scheduler is not behind a mutex. [`SchedCell`]
//! wraps an [`ActorCell`]: exactly one tokio task — the logic actor
//! (`crate::actor`, spawned by `net::run_impl`) — ever borrows it, every
//! borrow is checked against that owner, and a borrow never blocks. Before
//! P2a it was `Arc<parking_lot::Mutex<Scheduler>>` (P1's `SchedMutex`),
//! taken ≈ 6–8 times per datagram from the sender, receiver, report and
//! control tasks on different workers.
//!
//! **The rule kept from P1.** No quinn call is made while the scheduler is
//! borrowed. With one owner there is no lock nesting left to deadlock, but a
//! borrow alive across a quinn call still holds the logic actor's state
//! across a blocking wait on quinn's connection mutex; the witness keeps the
//! seam honest at no release-build cost.
//!
//! **The witness.** [`SchedGuard`] counts itself on a thread-local while
//! alive (`cfg(debug_assertions)` only), and every quinn-touching seam in
//! `transport::quic` calls [`assert_not_held`] first. The guard is `!Send`
//! (it holds an `ActorGuard`), so it can never be held across an `.await`
//! in the spawned actor: "held on this thread" is exactly "held across this
//! call". Release builds compile the counter and the check away.
//!
//! The newtype deliberately does not `Deref` to the inner cell: a bare
//! `ActorGuard` would bypass the witness.

use std::cell::Cell;
use std::sync::atomic::{AtomicU64, Ordering};

use super::Scheduler;
use crate::actor::{ActorCell, ActorGuard};

thread_local! {
    /// Scheduler guards alive on this thread (debug builds only).
    static HELD: Cell<u32> = const { Cell::new(0) };
}

/// Seam checks executed (debug builds; 0 in release). A test reads it to
/// prove the witness ran (MEASUREMENT DISCIPLINE rule 1).
static CHECKS: AtomicU64 = AtomicU64::new(0);
/// Seam checks that found the scheduler held (debug builds).
static VIOLATIONS: AtomicU64 = AtomicU64::new(0);
/// Scheduler borrows observed (debug builds): proves the counter is live,
/// so a zero `VIOLATIONS` is not a dead instrument.
static ACQUIRES: AtomicU64 = AtomicU64::new(0);
/// The first violating seam, for the failure message.
static FIRST: parking_lot::Mutex<Option<String>> = parking_lot::Mutex::new(None);

/// The scheduler, owned by the logic actor (an [`ActorCell`]), behind the
/// lock-order witness.
pub struct SchedCell(ActorCell<Scheduler>);

/// The scheduler borrow. Derefs to [`Scheduler`]. `!Send`.
pub struct SchedGuard<'a> {
    g: ActorGuard<'a, Scheduler>,
}

impl SchedCell {
    pub fn new(s: Scheduler) -> Self {
        Self(ActorCell::new(s))
    }

    /// Borrow the scheduler (the owner check and the re-borrow check are
    /// `ActorCell::borrow_mut`'s).
    #[inline]
    #[track_caller]
    pub fn borrow_mut(&self) -> SchedGuard<'_> {
        let g = self.0.borrow_mut();
        Self::enter();
        SchedGuard { g }
    }

    /// Borrow if free, without the owner assertion: for destructors that
    /// may run at runtime teardown off the actor's poll (`ActorCell`).
    pub fn try_borrow_mut(&self) -> Option<SchedGuard<'_>> {
        let g = self.0.try_borrow_mut()?;
        Self::enter();
        Some(SchedGuard { g })
    }

    #[inline]
    fn enter() {
        #[cfg(debug_assertions)]
        {
            HELD.with(|h| h.set(h.get() + 1));
            ACQUIRES.fetch_add(1, Ordering::Relaxed);
        }
    }
}

impl Drop for SchedGuard<'_> {
    #[inline]
    fn drop(&mut self) {
        #[cfg(debug_assertions)]
        HELD.with(|h| h.set(h.get().saturating_sub(1)));
    }
}

impl std::ops::Deref for SchedGuard<'_> {
    type Target = Scheduler;
    #[inline]
    fn deref(&self) -> &Scheduler {
        &self.g
    }
}

impl std::ops::DerefMut for SchedGuard<'_> {
    #[inline]
    fn deref_mut(&mut self) -> &mut Scheduler {
        &mut self.g
    }
}

/// Scheduler guards alive on the calling thread (always 0 in release).
pub fn held_on_this_thread() -> u32 {
    HELD.with(|h| h.get())
}

/// The quinn-seam check: called at the top of every `transport::quic` method
/// that touches a `quinn::Connection`. Debug builds count the check, and on
/// a violation record the seam and panic; release builds do nothing.
#[inline]
#[track_caller]
pub fn assert_not_held(seam: &'static str) {
    #[cfg(debug_assertions)]
    {
        CHECKS.fetch_add(1, Ordering::Relaxed);
        let held = held_on_this_thread();
        if held > 0 {
            VIOLATIONS.fetch_add(1, Ordering::Relaxed);
            let at = std::panic::Location::caller();
            let msg = format!(
                "lock order: quinn seam `{seam}` ({at}) called with {held} scheduler guard(s) held on this thread"
            );
            FIRST.lock().get_or_insert_with(|| msg.clone());
            panic!("{msg}");
        }
    }
    #[cfg(not(debug_assertions))]
    let _ = seam;
}

/// `(checks, violations, acquires)` so far in this process (all 0 in release).
pub fn witness_counts() -> (u64, u64, u64) {
    (
        CHECKS.load(Ordering::Relaxed),
        VIOLATIONS.load(Ordering::Relaxed),
        ACQUIRES.load(Ordering::Relaxed),
    )
}

/// The first recorded violation, if any.
pub fn first_violation() -> Option<String> {
    FIRST.lock().clone()
}

#[cfg(all(test, debug_assertions))]
mod tests {
    use super::*;
    use crate::scheduler::WallClock;
    use std::sync::Arc;

    /// The witness detects what it exists to detect: a seam check with a
    /// guard alive on this thread panics; after the guard drops it passes.
    #[test]
    fn a_seam_check_under_a_live_guard_panics_and_passes_after_drop() {
        let m = SchedCell::new(Scheduler::new(Arc::new(WallClock)));
        let g = m.borrow_mut();
        assert_eq!(held_on_this_thread(), 1);
        let r = std::panic::catch_unwind(|| assert_not_held("unit"));
        assert!(r.is_err(), "the check must fire with the scheduler held");
        drop(g);
        assert_eq!(held_on_this_thread(), 0);
        assert_not_held("unit");
        // A statement-scoped temporary is released at the `;`.
        let _n = m.borrow_mut().live_paths().len();
        assert_not_held("unit");
    }
}
