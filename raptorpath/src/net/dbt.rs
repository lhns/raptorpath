//! Macros for the `[DEBT]` research gauge (research §25). Release builds expand to the original
//! expressions, so the release binary is untouched; `test-seams` builds count and may skip.

/// The proactive-slot loop condition.
macro_rules! slot_cond {
    ($st:ident, $ctx:ident) => {{
        #[cfg(not(feature = "test-seams"))]
        let c = $st.repair_debt >= 1.0
            && $st.encoder.window_size() > 0
            && !($ctx.hg.on() && brake_spare(&*$ctx.hg, $st) <= 0.0);
        #[cfg(feature = "test-seams")]
        let c = $st.repair_debt >= 1.0
            && !crate::test_seams::debt_stop($st.encoder.window_size() == 0)
            && !crate::test_seams::debt_stop($ctx.hg.on() && brake_spare(&*$ctx.hg, $st) <= 0.0);
        c
    }};
}

/// `repair_debt` after an ACK / NACK reduction, floored at 0.
macro_rules! debt_reduce {
    ($debt:expr, $red:expr, $ack:expr) => {{
        #[cfg(not(feature = "test-seams"))]
        let d = ($debt - $red).max(0.0);
        #[cfg(feature = "test-seams")]
        let d = crate::test_seams::debt_reduce($debt, $red, $ack);
        d
    }};
}
