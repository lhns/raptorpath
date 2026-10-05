//! The logic actor (threading redesign P2a): ONE tokio task exclusively owns
//! the [`Scheduler`](crate::scheduler::Scheduler) and the
//! [`FecRateController`](crate::control::FecRateController), and every piece
//! of engine logic that reads or writes them — the window sender, the
//! receiver (decode → deliver → ack state, and on the client the inbound
//! `WindowAck` handling), the 2 s report, the control fast path and the
//! path-command processor — runs inside that task as a sub-future.
//!
//! Two pieces:
//!
//! * [`ActorCell`] — the owned state. Not a mutex: a borrow never blocks
//!   and never waits. It is a `RefCell` with an atomic borrow flag (so a
//!   concurrent borrow is a loud panic, never a data race) plus an owner
//!   check: the first borrow binds the cell to the tokio task (or, outside a
//!   task, the thread) it happened on, and every later borrow asserts it is
//!   on that same owner. The guard is `!Send`, so a guard held across an
//!   `.await` makes the actor's future `!Send` and the `tokio::spawn` that
//!   starts the actor does not compile — "no borrow across an await" is a
//!   compile-level fact, exactly as it was for the `parking_lot` guard it
//!   replaces.
//! * [`ActorSet`] — the sub-future poller. Each sub-future has its own waker
//!   that sets one bit of a ready mask; an actor poll polls exactly the
//!   sub-futures whose bit is set (a woken receiver does not re-poll the
//!   sender's `select!`). The parent task is woken only when the actor is
//!   NOT inside its own poll loop (Cats Effect's `notifyParked` rule): a
//!   wake between sub-futures of the running actor — the receiver handing an
//!   ack batch to the sender — is served in the same poll, with no scheduler
//!   round trip and no syscall. A wake from another task (a datagram reader,
//!   a timer) wakes the parked actor exactly once.
//!
//! Fairness: the poll loop runs while tokio's cooperative budget remains
//! (`coop::has_budget_remaining`, the runtime's own fairness rule) and for at
//! most [`ActorSet::pass_cap`] passes — one pass per sub-future, enough for a
//! wake chain through every sub-future once (receiver → sender is the hot
//! chain, length 2). The cap is a resource bound against a self-waking
//! sub-future, not a law. Past either bound the actor yields (wakes itself
//! and returns `Pending`).
//!
//! Identical at every path count and every (δ, ρ): the set of sub-futures is
//! fixed at construction and nothing here reads a dial.
//!
//! The compile-level fact, both sides. A borrow that ends before the await
//! is a `Send` future (it can be spawned):
//!
//! ```
//! use raptorpath::actor::ActorCell;
//! fn need_send<F: std::future::Future + Send>(_: F) {}
//! let cell = ActorCell::new(0u32);
//! need_send(async {
//!     *cell.borrow_mut() += 1;
//!     tokio::task::yield_now().await;
//! });
//! ```
//!
//! The same borrow held across the await is not — `tokio::spawn` of the
//! actor would not compile:
//!
//! ```compile_fail
//! use raptorpath::actor::ActorCell;
//! fn need_send<F: std::future::Future + Send>(_: F) {}
//! let cell = ActorCell::new(0u32);
//! need_send(async {
//!     let mut g = cell.borrow_mut();
//!     tokio::task::yield_now().await;
//!     *g += 1;
//! });
//! ```

use std::cell::UnsafeCell;
use std::future::Future;
use std::marker::PhantomData;
use std::pin::Pin;
use std::sync::atomic::{AtomicBool, AtomicU64, Ordering};
use std::sync::{Arc, OnceLock};
use std::task::{Context, Poll, Wake, Waker};

use futures_util::task::AtomicWaker;

// ── ActorCell ───────────────────────────────────────────────────────────

/// Who owns an [`ActorCell`]: the tokio task that first borrowed it, or —
/// outside any task (a `block_on` root, a unit test) — that thread.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
enum Owner {
    Task(tokio::task::Id),
    Thread(std::thread::ThreadId),
}

fn current_owner() -> Owner {
    match tokio::task::try_id() {
        Some(id) => Owner::Task(id),
        None => Owner::Thread(std::thread::current().id()),
    }
}

/// State owned by the logic actor. See the module docs.
pub struct ActorCell<T> {
    borrowed: AtomicBool,
    owner: OnceLock<Owner>,
    value: UnsafeCell<T>,
}

// SAFETY: access to `value` is gated by `borrowed` (acquire on take,
// release on drop), so at most one `ActorGuard` exists at any instant and
// every access happens-after the previous guard's release — the
// `AtomicRefCell` argument. `T: Send` because the value may be dropped or
// borrowed on whichever worker thread polls the owning task.
unsafe impl<T: Send> Send for ActorCell<T> {}
unsafe impl<T: Send> Sync for ActorCell<T> {}

impl<T> ActorCell<T> {
    pub fn new(value: T) -> Self {
        Self { borrowed: AtomicBool::new(false), owner: OnceLock::new(), value: UnsafeCell::new(value) }
    }

    /// Exclusive access. Panics if the cell is already borrowed (a borrow
    /// held across an `.await` cannot compile in the spawned actor, so this
    /// is a same-poll re-borrow bug) or if called from a task other than the
    /// owner (the actor invariant: only the logic actor touches it).
    #[inline]
    #[track_caller]
    pub fn borrow_mut(&self) -> ActorGuard<'_, T> {
        let me = current_owner();
        let owner = *self.owner.get_or_init(|| me);
        assert!(
            owner == me,
            "ActorCell borrowed off its owner: owned by {owner:?}, borrowed from {me:?} \
             (only the logic actor may touch the scheduler / FEC controller)"
        );
        if self
            .borrowed
            .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
            .is_err()
        {
            panic!("ActorCell already borrowed (re-borrow within one poll)");
        }
        ActorGuard { cell: self, _not_send: PhantomData }
    }

    /// Exclusive access if the cell is free, with no owner assertion. For
    /// destructors only (a sub-future dropped at runtime teardown may be
    /// dropped on a thread that is not polling the actor); `None` when the
    /// cell is borrowed.
    pub fn try_borrow_mut(&self) -> Option<ActorGuard<'_, T>> {
        self.borrowed
            .compare_exchange(false, true, Ordering::Acquire, Ordering::Relaxed)
            .ok()
            .map(|_| ActorGuard { cell: self, _not_send: PhantomData })
    }

    pub fn into_inner(self) -> T {
        self.value.into_inner()
    }
}

/// The borrow. `!Send` (see the module docs).
pub struct ActorGuard<'a, T> {
    cell: &'a ActorCell<T>,
    _not_send: PhantomData<*const ()>,
}

impl<T> Drop for ActorGuard<'_, T> {
    #[inline]
    fn drop(&mut self) {
        self.cell.borrowed.store(false, Ordering::Release);
    }
}

impl<T> std::ops::Deref for ActorGuard<'_, T> {
    type Target = T;
    #[inline]
    fn deref(&self) -> &T {
        // SAFETY: the guard holds the exclusive borrow flag.
        unsafe { &*self.cell.value.get() }
    }
}

impl<T> std::ops::DerefMut for ActorGuard<'_, T> {
    #[inline]
    fn deref_mut(&mut self) -> &mut T {
        // SAFETY: the guard holds the exclusive borrow flag.
        unsafe { &mut *self.cell.value.get() }
    }
}

// ── ActorSet ────────────────────────────────────────────────────────────

/// The sub-future poller's shared wake state.
struct Shared {
    /// Bit `i` set = sub-future `i` was woken and must be polled.
    ready: AtomicU64,
    /// True while the actor is inside its poll loop: a wake then only sets
    /// its bit (the loop re-reads the mask before it returns).
    polling: AtomicBool,
    /// The actor task's waker.
    parent: AtomicWaker,
    /// Wakes forwarded to the parent task (a parked actor woken). Read by
    /// tests: one ack batch from a reader = one parent wake.
    parent_wakes: AtomicU64,
}

struct SlotWaker {
    shared: Arc<Shared>,
    bit: u64,
}

impl Wake for SlotWaker {
    fn wake(self: Arc<Self>) {
        self.wake_by_ref();
    }

    fn wake_by_ref(self: &Arc<Self>) {
        // SeqCst on both sides with the poll loop's exit (`polling = false`
        // then re-read `ready`): either this wake sees `polling == false`
        // and wakes the parent, or the loop sees the bit — never neither.
        self.shared.ready.fetch_or(self.bit, Ordering::SeqCst);
        if !self.shared.polling.load(Ordering::SeqCst) {
            self.shared.parent_wakes.fetch_add(1, Ordering::Relaxed);
            self.shared.parent.wake();
        }
    }
}

type SubFuture<'a> = Pin<Box<dyn Future<Output = ()> + Send + 'a>>;

struct Slot<'a> {
    name: &'static str,
    fut: Option<SubFuture<'a>>,
    waker: Waker,
}

/// A fixed set of named sub-futures driven by one task. [`ActorSet::run`]
/// resolves with the name of the first sub-future to complete (any
/// sub-future ending ends the tunnel, as any task ending did before P2a).
pub struct ActorSet<'a> {
    slots: Vec<Slot<'a>>,
    shared: Arc<Shared>,
}

/// Wake-path counters of an [`ActorSet`], for tests and diagnosis.
#[derive(Clone)]
pub struct ActorStats {
    shared: Arc<Shared>,
}

impl ActorStats {
    /// Wakes forwarded to the (parked) actor task so far.
    pub fn parent_wakes(&self) -> u64 {
        self.shared.parent_wakes.load(Ordering::Relaxed)
    }
}

impl<'a> Default for ActorSet<'a> {
    fn default() -> Self {
        Self::new()
    }
}

impl<'a> ActorSet<'a> {
    pub fn new() -> Self {
        Self {
            slots: Vec::new(),
            shared: Arc::new(Shared {
                ready: AtomicU64::new(0),
                polling: AtomicBool::new(false),
                parent: AtomicWaker::new(),
                parent_wakes: AtomicU64::new(0),
            }),
        }
    }

    /// Add a named sub-future. It is first polled on the actor's first poll.
    pub fn push(&mut self, name: &'static str, fut: impl Future<Output = ()> + Send + 'a) {
        let i = self.slots.len();
        assert!(i < 64, "ActorSet holds at most 64 sub-futures (one ready bit each)");
        let bit = 1u64 << i;
        let waker = Waker::from(Arc::new(SlotWaker { shared: self.shared.clone(), bit }));
        self.slots.push(Slot { name, fut: Some(Box::pin(fut)), waker });
        // Initially ready.
        self.shared.ready.fetch_or(bit, Ordering::SeqCst);
    }

    pub fn stats(&self) -> ActorStats {
        ActorStats { shared: self.shared.clone() }
    }

    /// The pass cap: one pass per sub-future (module docs).
    pub fn pass_cap(&self) -> usize {
        self.slots.len().max(1)
    }

    /// Drive the set until a sub-future completes; resolves with its name.
    /// Every sub-future that is ready in the pass in which the first one
    /// completes is still polled in that pass (a shutdown broadcast reaches
    /// every sub-future waiting on it before the actor ends).
    pub async fn run(mut self) -> &'static str {
        std::future::poll_fn(move |cx| self.poll_once(cx)).await
    }

    fn poll_once(&mut self, cx: &mut Context<'_>) -> Poll<&'static str> {
        self.shared.parent.register(cx.waker());
        self.shared.polling.store(true, Ordering::SeqCst);
        let mut done: Option<&'static str> = None;
        let mut passes = 0usize;
        loop {
            let bits = self.shared.ready.swap(0, Ordering::SeqCst);
            if bits == 0 {
                self.shared.polling.store(false, Ordering::SeqCst);
                // Close the race with a wake that saw `polling == true`.
                if self.shared.ready.load(Ordering::SeqCst) == 0 {
                    break;
                }
                self.shared.polling.store(true, Ordering::SeqCst);
                continue;
            }
            passes += 1;
            for (i, slot) in self.slots.iter_mut().enumerate() {
                if bits & (1u64 << i) == 0 {
                    continue;
                }
                let Some(fut) = slot.fut.as_mut() else { continue };
                let mut scx = Context::from_waker(&slot.waker);
                if fut.as_mut().poll(&mut scx).is_ready() {
                    slot.fut = None;
                    done.get_or_insert(slot.name);
                }
            }
            if done.is_some() {
                self.shared.polling.store(false, Ordering::SeqCst);
                break;
            }
            if passes >= self.pass_cap() || !tokio::task::coop::has_budget_remaining() {
                // Yield: leave the remaining bits set and come back.
                self.shared.polling.store(false, Ordering::SeqCst);
                if self.shared.ready.load(Ordering::SeqCst) != 0 {
                    cx.waker().wake_by_ref();
                }
                break;
            }
        }
        match done {
            Some(name) => Poll::Ready(name),
            None => Poll::Pending,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::sync::atomic::AtomicUsize;

    #[test]
    fn a_borrow_off_the_owner_thread_panics() {
        let c = Arc::new(ActorCell::new(5u32));
        *c.borrow_mut() += 1; // binds the owner: this test thread
        let c2 = c.clone();
        let r = std::thread::spawn(move || {
            let _g = c2.borrow_mut();
        })
        .join();
        assert!(r.is_err(), "a borrow from a second thread must panic");
        assert_eq!(*c.borrow_mut(), 6);
    }

    #[test]
    fn a_reborrow_within_one_scope_panics_and_try_borrow_returns_none() {
        let c = ActorCell::new(1u8);
        let g = c.borrow_mut();
        assert!(c.try_borrow_mut().is_none());
        let r = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| {
            let _h = c.borrow_mut();
        }));
        assert!(r.is_err());
        drop(g);
        assert!(c.try_borrow_mut().is_some());
    }

    /// Two sub-futures of one actor share a cell; both borrow it, in turn,
    /// from the one owning task.
    #[tokio::test(flavor = "multi_thread", worker_threads = 2)]
    async fn sub_futures_of_one_actor_share_the_cell() {
        let h = tokio::spawn(async {
            let cell = ActorCell::new(0u64);
            let (tx, mut rx) = tokio::sync::mpsc::channel::<u64>(8);
            let mut set = ActorSet::new();
            let c = &cell;
            set.push("a", async move {
                for i in 1..=3 {
                    *c.borrow_mut() += i;
                    tx.send(i).await.unwrap();
                    tokio::task::yield_now().await;
                }
            });
            set.push("b", async move {
                while let Some(i) = rx.recv().await {
                    *c.borrow_mut() += 10 * i;
                }
                std::future::pending::<()>().await;
            });
            let first = set.run().await;
            assert_eq!(first, "a");
            // "b" may not have drained the last value: a's completion ends
            // the set in the pass it happens in.
            let v = *cell.borrow_mut();
            v
        });
        let v = h.await.unwrap();
        assert!(v >= 1 + 2 + 3 + 10 + 20, "{v}");
    }

    /// The wake rule: a sibling wake inside the running actor costs no
    /// parent wake; one external wake of a parked actor costs exactly one.
    #[tokio::test]
    async fn an_internal_wake_is_served_in_the_same_poll() {
        let note = Arc::new(tokio::sync::Notify::new());
        let (tx, mut rx) = tokio::sync::mpsc::channel::<u32>(8);
        let served = Arc::new(AtomicUsize::new(0));
        let mut set = ActorSet::new();
        let (n1, n2, s2) = (note.clone(), note.clone(), served.clone());
        set.push("consumer", async move {
            n1.notified().await;
            s2.fetch_add(1, Ordering::SeqCst);
        });
        set.push("producer", async move {
            let mut buf = Vec::new();
            rx.recv_many(&mut buf, 8).await;
            n2.notify_one();
            std::future::pending::<()>().await;
        });
        let stats = set.stats();
        let h = tokio::spawn(set.run());
        // Let the actor park on both waits.
        for _ in 0..4 {
            tokio::task::yield_now().await;
        }
        let w0 = stats.parent_wakes();
        tx.send(1).await.unwrap();
        tx.send(2).await.unwrap();
        let name = h.await.unwrap();
        assert_eq!(name, "consumer");
        assert_eq!(served.load(Ordering::SeqCst), 1);
        assert_eq!(
            stats.parent_wakes() - w0,
            1,
            "two sends to a parked actor, one wake; the producer→consumer wake rode the same poll"
        );
    }
}
