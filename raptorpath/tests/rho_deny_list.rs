//! Engine source deny test for the NO-MODE-SWITCH invariant (CLAUDE.md;
//! ADR-0084 Amendment 1 item 2, Amendment 3 decision 1): no comparison on the
//! retention ρ, or on a bit derived from it, selects a branch in engine code,
//! except at sites the owner accepted in an ADR.
//!
//! Main is still before the flag removal (Amendment 1 item 1, brief step 2).
//! Retention enters the engine as the bool `window_reliable`
//! (`config::resolve`: `unwrap_or(hint != Realtime)`), which is `ρ ≥ 1` under
//! another name, and the numeric ρ is the literal `contract_rho = 1.0`. So:
//!
//! (a) **ρ itself.** A comparison operator with a retention-ρ identifier
//!     (`RHO`) in either operand, a `match` on one, an ordering method
//!     (`partial_cmp`, `total_cmp`, `lt`, ...) on one, and the binding of a
//!     bare ρ value to a name outside `RHO` (`let r = window_rho;`) all fail,
//!     outside the bodies in `RHO_ALLOWED` (Amendment 1 item 2 (a)).
//! (b) **The bit.** Every occurrence of an identifier in `BIT` (or containing
//!     `rho1_debt`, the bit's mid-stack name) is attributed to its file and
//!     enclosing fn, struct or macro. The counts must equal `ACCEPTED` plus
//!     `DEBT` exactly: a new reader fails, a rise fails, and a fall fails
//!     until the table is lowered in the same commit. Plumbing is counted.
//!
//! `ACCEPTED` holds only rows of Amendment 3's `rho1-debt-exception` block,
//! which this test parses from the ADR; growing that block needs a new ADR.
//! Those rows name the post-step-2 spelling (`rho1_debt`); here they are
//! mapped to the same sites under today's names.
//!
//! `DEBT` and `RHO_DEBT` are NOT accepted exceptions. They are the recorded
//! debt CLAUDE.md requires to be bounded by a test: the flag's readers that
//! the ADR-0084 engine change removes (brief §1 groups A, B, D and the
//! plumbing) and the (C) sites `rho-step-sites.md` rewrites. Each row cites
//! its source. They may only shrink: their ceilings are pinned below.
//!
//! Brief step 3 (`docs/derivations/adr84-engine-brief.md`) reshapes this file
//! when the flag goes: the old names become forbidden outright (form (c)) and
//! the ratchet moves to `rho1_debt`.
//!
//! This is a tripwire, not a proof. It sees the bit's own names and the
//! lines that derive other names from it (each such line reads a `BIT`
//! identifier and is counted), but not the downstream readers of those
//! derived names (`plain_dyn_cap`, `recov_mp`, `emit_batch_on`,
//! `plain_inorder`, `request_arm`, `window_generation`, ...), nor a ρ value
//! passed as an argument to a parameter of another name. Review owns those.

use std::collections::BTreeMap;
use std::fs;
use std::path::{Path, PathBuf};

/// Retention-ρ identifiers (Amendment 1 item 2 (a)).
const RHO: &[&str] = &["rho", "window_rho", "contract_rho", "recv_rho", "peer_rho"];

/// The only bodies allowed to compare ρ: (file, fn). Each is defined at most
/// once (exactly once once the flag is gone; neither exists on main yet).
const RHO_ALLOWED: &[(&str, &str)] = &[
    ("config.rs", "check_window_rho"),
    ("net/rho_debt.rs", "rho1_debt_bit"),
];

/// The bit's names on main: the flag and its plumbing names (Amendment 1
/// item 2 (c)), plus the two derived bits the ADR treats as the bit itself
/// (`shed_on`, B1 and Amendment 3's `shed_recv_hold` row; `recv_shed_on`,
/// C11). Identifiers containing `rho1_debt` count too.
const BIT: &[&str] = &[
    "reliable",
    "window_reliable",
    "recv_window_reliable",
    "sender_window_reliable",
    "hold_on_full",
    "new_reliable",
    "shed_on",
    "recv_shed_on",
];

/// Accepted exceptions: (file, scope today, count, Amendment 3 row fn, sites).
/// Only the C9, C10, C11 and C8 reads and the receiver's own plumbing.
#[rustfmt::skip]
const ACCEPTED: &[(&str, &str, u32, &str, &str)] = &[
    ("config.rs", "resolve", 1, "check_window_rho", "C8 corner refusal `!window_reliable`"),
    ("net/mod.rs", "run_impl", 3, "run_impl", "the receiver's bit `recv_window_reliable`, passed to run_receiver"),
    ("net/receiver.rs", "run_receiver", 14, "run_receiver", "param; C9 buffer pick; C10 delivery; C11 recv_shed_on and its arms"),
    ("net/reorder.rs", "ReorderBuffer", 1, "ReorderBuffer", "C9 struct field"),
    ("net/reorder.rs", "new_reliable", 2, "new_rho1_debt", "C9 constructor"),
    ("net/reorder.rs", "push_with_time", 1, "push_with_time", "C9 force-drain"),
    ("net/reorder.rs", "drain_expired", 1, "drain_expired", "C9 expiry"),
    ("net/reorder.rs", "oldest_deadline", 1, "oldest_deadline", "C9 deadline"),
    ("net/delivery.rs", "WindowDelivery", 1, "WindowDelivery", "C10 struct field"),
    ("net/delivery.rs", "new", 2, "new", "C10 constructor"),
    ("net/delivery.rs", "offer", 1, "offer", "C10 hold/drop"),
    ("net/shed.rs", "shed_recv_hold", 2, "shed_recv_hold", "C11 the expiry's hold"),
];

/// Recorded debt on the bit: (file, scope, count, source). Site ids are
/// brief §1 (`adr84-engine-brief.md`, lines on 060db8af); C rows are paper
/// §11.3 rows and ledger G01–G12 (C5: S09), roadmap `model-rho-step-sites`;
/// A, B, D and plumbing leave with the engine change, roadmap
/// `rec-evict-blocker-unresolved` (ADR-0084 Amendment 1 item 1).
#[rustfmt::skip]
const DEBT: &[(&str, &str, u32, &str)] = &[
    ("config.rs", "RaptorpathConfig", 1, "plumbing: the TOML key (tombstoned, Am.1 item 6)"),
    ("config.rs", "merge", 3, "plumbing: the overlay merge"),
    ("config.rs", "resolve", 3, "the bit from the hint (Am.1 item 1: the window_rho preset); plumbing"),
    ("main.rs", "PerfArgs", 1, "plumbing: --window-reliable (tombstoned, Am.1 item 6)"),
    ("main.rs", "RunArgs", 1, "plumbing: --window-reliable (tombstoned, Am.1 item 6)"),
    ("main.rs", "async_main", 1, "plumbing"),
    ("main.rs", "cmd_run", 2, "plumbing"),
    ("main.rs", "cmd_perf", 2, "plumbing"),
    ("net/account.rs", "Account", 1, "A3, D3: the account's seat"),
    ("net/account.rs", "clamp_lo", 2, "A3"),
    ("net/account.rs", "new", 2, "D3"),
    ("net/account.rs", "note_window", 1, "A3"),
    ("net/account.rs", "read", 1, "A3"),
    ("net/account.rs", "line", 1, "D3: [ACCT] reliable="),
    ("net/diag.rs", "report", 3, "plumbing; D4; B1 (shed_on)"),
    ("net/emit_source.rs", "emit_source", 5, "A1; C1 source and correction (G01); B1 (shed_on)"),
    ("net/mod.rs", "PeerConfig", 1, "plumbing"),
    ("net/mod.rs", "run_impl", 14, "D1; plumbing; A9-A12; C2 (G02); C6 (G06); C7 (G07)"),
    ("net/mod.rs", "run_window_sender", 14, "plumbing; A4; A5; A8; B1; C6 (G06); D2; D3; D4"),
    ("net/receiver.rs", "run_receiver", 2, "C12 hole timer (G12), not an Am.3 row"),
    ("net/reorder.rs", "new", 1, "C9 evicting default `reliable: false`, not an Am.3 row"),
    ("net/sack.rs", "request_law_armed", 2, "C6 (G06)"),
    ("net/sender_phases.rs", "ServeGapsCtx", 1, "plumbing"),
    ("net/sender_phases.rs", "AckAdvanceCtx", 1, "plumbing"),
    ("net/sender_phases.rs", "gap_clamp!", 2, "A3"),
    ("net/sender_phases.rs", "on_ack_advance", 2, "plumbing; A7"),
    ("net/sender_phases.rs", "serve_gaps", 6, "plumbing; A2; A3; B1; C1 NACK resend and repair margin (G01)"),
    ("net/sender_policy.rs", "SenderPolicy", 2, "plumbing (reliable; shed_on, B1)"),
    ("net/sender_policy.rs", "resolve", 10, "plumbing; A6; B1; C2 (G02); C3 (G03); C4 (G04); C5 (S09)"),
    ("net/shed.rs", "shed_armed", 2, "B1"),
];

/// Recorded debt on ρ itself: (file, scope, count, source).
#[rustfmt::skip]
const RHO_DEBT: &[(&str, &str, u32, &str)] = &[
    ("net/late.rs", "lstar_us", 1, "the healing fraction ρ̂_heal, not retention: renamed `rho_heal` by Amendment 1 item 2 (a) / brief step 2"),
];

/// Ceilings: the debt lists may only shrink. Lower these with the tables;
/// never raise them (growing debt needs an owner decision in an ADR).
const DEBT_ROWS_MAX: usize = 30;
const DEBT_COUNT_MAX: u32 = 90;
const RHO_DEBT_COUNT_MAX: u32 = 1;
/// Amendment 3's block has 13 rows; it may only lose rows.
const EXCEPTION_ROWS_MAX: usize = 13;

const ADR: &str = "docs/adr/0084-every-verdict-reaches-the-receiver.md";

// ---------------------------------------------------------------- lexer

#[derive(Clone, Debug)]
struct Tok {
    s: String,
    line: usize,
}

fn is_ident_start(c: char) -> bool {
    c.is_alphabetic() || c == '_'
}

fn is_ident(s: &str) -> bool {
    s.chars().next().is_some_and(is_ident_start)
}

const PUNCT3: &[&str] = &["..=", "...", "<<=", ">>="];
const PUNCT2: &[&str] = &[
    "::", "->", "=>", "==", "!=", "<=", ">=", "&&", "||", "+=", "-=", "*=", "/=", "%=", "^=", "&=",
    "|=", "<<", ">>", "..",
];

/// Tokens of `src` with comments dropped and every string or char literal
/// replaced by a `""` token, so neither can trip the scan.
fn lex(src: &str) -> Vec<Tok> {
    let b: Vec<char> = src.chars().collect();
    let n = b.len();
    let at = |i: usize| b.get(i).copied().unwrap_or('\0');
    let mut out = Vec::new();
    let mut line = 1;
    let mut i = 0;
    while i < n {
        let c = b[i];
        if c == '\n' {
            line += 1;
            i += 1;
            continue;
        }
        if c.is_whitespace() {
            i += 1;
            continue;
        }
        if c == '/' && at(i + 1) == '/' {
            while i < n && b[i] != '\n' {
                i += 1;
            }
            continue;
        }
        if c == '/' && at(i + 1) == '*' {
            let mut d = 0;
            while i < n {
                if b[i] == '/' && at(i + 1) == '*' {
                    d += 1;
                    i += 2;
                } else if b[i] == '*' && at(i + 1) == '/' {
                    d -= 1;
                    i += 2;
                    if d == 0 {
                        break;
                    }
                } else {
                    if b[i] == '\n' {
                        line += 1;
                    }
                    i += 1;
                }
            }
            continue;
        }
        let tok_line = line;
        // Raw strings (r"..", r#".."#, br".."), raw identifiers (r#name).
        if c == 'r' || (c == 'b' && at(i + 1) == 'r') {
            let mut j = i + if c == 'b' { 2 } else { 1 };
            let mut hashes = 0;
            while at(j) == '#' {
                hashes += 1;
                j += 1;
            }
            if at(j) == '"' {
                j += 1;
                while j < n {
                    if b[j] == '"' && (0..hashes).all(|k| at(j + 1 + k) == '#') {
                        j += 1 + hashes;
                        break;
                    }
                    if b[j] == '\n' {
                        line += 1;
                    }
                    j += 1;
                }
                out.push(Tok {
                    s: "\"\"".into(),
                    line: tok_line,
                });
                i = j;
                continue;
            }
            if c == 'r' && hashes == 1 && is_ident_start(at(j)) {
                i = j; // lexed as a plain identifier below
            }
        }
        let c = b[i];
        if c == '"' || (c == 'b' && at(i + 1) == '"') {
            let mut j = i + if c == 'b' { 2 } else { 1 };
            while j < n && b[j] != '"' {
                if b[j] == '\\' {
                    j += 1;
                }
                if at(j) == '\n' {
                    line += 1;
                }
                j += 1;
            }
            out.push(Tok {
                s: "\"\"".into(),
                line: tok_line,
            });
            i = j + 1;
            continue;
        }
        if c == '\'' || (c == 'b' && at(i + 1) == '\'') {
            let j0 = i + if c == 'b' { 2 } else { 1 };
            if at(j0) == '\\' {
                let mut j = j0 + 1;
                while j < n && b[j] != '\'' {
                    j += 1;
                }
                out.push(Tok {
                    s: "\"\"".into(),
                    line: tok_line,
                });
                i = j + 1;
                continue;
            }
            if at(j0 + 1) == '\'' {
                out.push(Tok {
                    s: "\"\"".into(),
                    line: tok_line,
                });
                i = j0 + 2;
                continue;
            }
            if c == '\'' {
                // A lifetime or a loop label.
                let mut j = j0;
                while j < n && (b[j].is_alphanumeric() || b[j] == '_') {
                    j += 1;
                }
                out.push(Tok {
                    s: "'lt".into(),
                    line: tok_line,
                });
                i = j;
                continue;
            }
        }
        if is_ident_start(c) {
            let mut j = i;
            while j < n && (b[j].is_alphanumeric() || b[j] == '_') {
                j += 1;
            }
            out.push(Tok {
                s: b[i..j].iter().collect(),
                line: tok_line,
            });
            i = j;
            continue;
        }
        if c.is_ascii_digit() {
            let mut j = i;
            while j < n
                && (b[j].is_alphanumeric()
                    || b[j] == '_'
                    || (b[j] == '.' && at(j + 1).is_ascii_digit()))
            {
                j += 1;
            }
            out.push(Tok {
                s: "0".into(),
                line: tok_line,
            });
            i = j;
            continue;
        }
        let rest: String = b[i..n.min(i + 3)].iter().collect();
        let p = PUNCT3
            .iter()
            .chain(PUNCT2)
            .find(|p| rest.starts_with(**p))
            .map(|p| p.to_string())
            .unwrap_or_else(|| c.to_string());
        i += p.chars().count();
        out.push(Tok {
            s: p,
            line: tok_line,
        });
    }
    out
}

// ---------------------------------------------------------------- scopes

/// A kept (non-test) token with its enclosing fn, struct, enum or macro.
struct Kept {
    s: String,
    line: usize,
    scope: String,
}

/// One file: its kept tokens and the names of its `#[cfg(test)] mod x;`.
struct FileScan {
    toks: Vec<Kept>,
    test_mods: Vec<String>,
}

fn is_test_cfg(attr: &[Tok]) -> bool {
    attr.first().is_some_and(|t| t.s == "cfg")
        && attr.iter().any(|t| t.s == "test")
        && !attr.iter().any(|t| t.s == "not")
}

/// Drops `#[cfg(test)]` items and attributes each other token to its scope.
fn scope_tokens(toks: &[Tok]) -> FileScan {
    let n = toks.len();
    let s = |i: usize| toks.get(i).map(|t| t.s.as_str()).unwrap_or("");
    let mut out = Vec::new();
    let mut test_mods = Vec::new();
    // (scope name, brace depth it opened at)
    let mut stack: Vec<(String, i32)> = Vec::new();
    let mut depth = 0i32;
    let mut pending: Option<String> = None;
    let mut skip_next = false;
    let mut i = 0;
    while i < n {
        // Attributes: `#[..]` and `#![..]`.
        if s(i) == "#" && (s(i + 1) == "[" || (s(i + 1) == "!" && s(i + 2) == "[")) {
            let inner = s(i + 1) == "!";
            let open = if inner { i + 2 } else { i + 1 };
            let mut j = open;
            let mut d = 0;
            while j < n {
                match s(j) {
                    "[" => d += 1,
                    "]" => {
                        d -= 1;
                        if d == 0 {
                            break;
                        }
                    }
                    _ => {}
                }
                j += 1;
            }
            if is_test_cfg(&toks[open + 1..j.min(n)]) {
                if inner {
                    return FileScan {
                        toks: Vec::new(),
                        test_mods,
                    };
                }
                skip_next = true;
            }
            i = j + 1;
            continue;
        }
        if skip_next {
            skip_next = false;
            // `[pub[(..)]] mod NAME;` names a test-only file.
            let mut k = i;
            if s(k) == "pub" {
                k += 1;
                if s(k) == "(" {
                    while k < n && s(k) != ")" {
                        k += 1;
                    }
                    k += 1;
                }
            }
            if s(k) == "mod" && s(k + 2) == ";" {
                test_mods.push(s(k + 1).to_string());
            }
            // Skip the item: to its `;` or `,`, or through its braced body.
            let mut j = i;
            let mut d = 0;
            while j < n {
                match s(j) {
                    "{" | "(" | "[" => d += 1,
                    "}" | ")" | "]" => {
                        if d == 0 {
                            j -= 1; // the parent's closer: not ours
                            break;
                        }
                        d -= 1;
                        if d == 0 && s(j) == "}" {
                            break;
                        }
                    }
                    ";" | "," if d == 0 => break,
                    _ => {}
                }
                j += 1;
            }
            i = j + 1;
            continue;
        }
        let t = s(i);
        match t {
            "fn" | "struct" | "enum" | "union" | "trait" if is_ident(s(i + 1)) => {
                pending = Some(s(i + 1).to_string());
            }
            "macro_rules" if s(i + 1) == "!" && is_ident(s(i + 2)) => {
                pending = Some(format!("{}!", s(i + 2)));
            }
            _ => {}
        }
        let scope = pending
            .clone()
            .or_else(|| stack.last().map(|e| e.0.clone()))
            .unwrap_or_default();
        out.push(Kept {
            s: t.to_string(),
            line: toks[i].line,
            scope,
        });
        match t {
            "{" => {
                depth += 1;
                let name = pending
                    .take()
                    .or_else(|| stack.last().map(|e| e.0.clone()))
                    .unwrap_or_default();
                stack.push((name, depth));
            }
            "}" => {
                if stack.last().is_some_and(|e| e.1 == depth) {
                    stack.pop();
                }
                depth -= 1;
            }
            ";" => pending = None,
            _ => {}
        }
        i += 1;
    }
    FileScan {
        toks: out,
        test_mods,
    }
}

// ---------------------------------------------------------------- form (a)

const CMP: &[&str] = &["<", "<=", ">", ">=", "==", "!="];
const ORDER_METHODS: &[&str] = &[
    "partial_cmp",
    "total_cmp",
    "lt",
    "le",
    "gt",
    "ge",
    "eq",
    "ne",
];
const BOUNDARY: &[&str] = &[
    ";", ",", "{", "}", "=", "=>", "&&", "||", "if", "while", "return", "let", "match", "else",
    ":", "in", "+=", "-=", "*=", "/=", "|=", "&=", "->", "break",
];

/// Indices of `<`/`>` that are generic brackets, not comparisons.
fn generic_brackets(t: &[Kept]) -> Vec<bool> {
    let n = t.len();
    let mut g = vec![false; n];
    for i in 0..n {
        if t[i].s != "<" || i == 0 {
            continue;
        }
        let p = t[i - 1].s.as_str();
        let pp = if i >= 2 { t[i - 2].s.as_str() } else { "" };
        let generic = p == "::"
            || p == "impl"
            || p.chars().next().is_some_and(|c| c.is_uppercase())
            || matches!(
                pp,
                "fn" | "struct" | "enum" | "trait" | "type" | "union" | "impl"
            );
        if !generic {
            continue;
        }
        let mut d = 0;
        for j in i..n {
            match t[j].s.as_str() {
                "<" => d += 1,
                ">" => d -= 1,
                ">>" => d -= 2,
                ";" | "{" => break,
                _ => {}
            }
            g[j] |= matches!(t[j].s.as_str(), "<" | ">" | ">>");
            if d <= 0 {
                break;
            }
        }
    }
    g
}

fn is_rho(s: &str) -> bool {
    RHO.contains(&s)
}

/// Token range of the operand left of `k` (exclusive).
fn left_operand(t: &[Kept], g: &[bool], k: usize) -> std::ops::Range<usize> {
    let mut j = k;
    let mut d = 0;
    while j > 0 {
        let s = t[j - 1].s.as_str();
        match s {
            ")" | "]" => d += 1,
            "(" | "[" => {
                if d == 0 {
                    break;
                }
                d -= 1;
            }
            _ if d == 0 && (BOUNDARY.contains(&s) || (CMP.contains(&s) && !g[j - 1])) => break,
            _ => {}
        }
        j -= 1;
    }
    j..k
}

/// Token range of the operand right of `k` (exclusive).
fn right_operand(t: &[Kept], g: &[bool], k: usize) -> std::ops::Range<usize> {
    let mut j = k + 1;
    let mut d = 0;
    while j < t.len() {
        let s = t[j].s.as_str();
        match s {
            "(" | "[" => d += 1,
            ")" | "]" => {
                if d == 0 {
                    break;
                }
                d -= 1;
            }
            _ if d == 0 && (BOUNDARY.contains(&s) || (CMP.contains(&s) && !g[j])) => break,
            _ => {}
        }
        j += 1;
    }
    k + 1..j
}

/// Token range of the value bound after `=` or `:` at `k`.
fn value_after(t: &[Kept], k: usize) -> std::ops::Range<usize> {
    let mut j = k + 1;
    let mut d = 0;
    while j < t.len() {
        match t[j].s.as_str() {
            "(" | "[" => d += 1,
            ")" | "]" if d == 0 => break,
            ")" | "]" => d -= 1,
            ";" | "," | "{" | "}" | "=" if d == 0 => break,
            _ => {}
        }
        j += 1;
    }
    k + 1..j
}

fn has_rho(t: &[Kept], r: std::ops::Range<usize>) -> bool {
    t[r].iter().any(|k| is_rho(&k.s))
}

/// A bare ρ value: `[&|*]* (ident (.|::))* RHO [as TYPE]`.
fn is_bare_rho(t: &[Kept]) -> bool {
    let mut v: Vec<&str> = t.iter().map(|k| k.s.as_str()).collect();
    if v.len() >= 2 && v[v.len() - 2] == "as" {
        v.truncate(v.len() - 2);
    }
    while v.first().is_some_and(|s| *s == "&" || *s == "*") {
        v.remove(0);
    }
    if !v.last().is_some_and(|s| is_rho(s)) {
        return false;
    }
    v.iter().enumerate().all(|(i, s)| {
        if i % 2 == 0 {
            is_ident(s)
        } else {
            *s == "." || *s == "::"
        }
    })
}

/// Form (a) findings in one file: (scope, line, what).
fn rho_findings(t: &[Kept]) -> Vec<(String, usize, String)> {
    let g = generic_brackets(t);
    let mut out = Vec::new();
    let mut hit =
        |k: usize, what: &str| out.push((t[k].scope.clone(), t[k].line, what.to_string()));
    for k in 0..t.len() {
        let s = t[k].s.as_str();
        if CMP.contains(&s) && !g[k] {
            if has_rho(t, left_operand(t, &g, k)) || has_rho(t, right_operand(t, &g, k)) {
                hit(k, &format!("comparison `{s}` on ρ"));
            }
        } else if s == "match" {
            let mut j = k + 1;
            let mut d = 0;
            while j < t.len() && !(d == 0 && t[j].s == "{") {
                match t[j].s.as_str() {
                    "(" | "[" => d += 1,
                    ")" | "]" => d -= 1,
                    _ => {}
                }
                j += 1;
            }
            if has_rho(t, k + 1..j) {
                hit(k, "`match` on ρ");
            }
        } else if ORDER_METHODS.contains(&s)
            && k > 0
            && t[k - 1].s == "."
            && t.get(k + 1).is_some_and(|x| x.s == "(")
        {
            if has_rho(t, left_operand(t, &g, k - 1)) || has_rho(t, right_operand(t, &g, k)) {
                hit(k, &format!("`.{s}` on ρ"));
            }
        } else if s == "=" || s == ":" {
            // `name = <bare ρ>` / `name: <bare ρ>` / `let name[: T] = <bare ρ>`.
            let r = value_after(t, k);
            if r.is_empty() || !is_bare_rho(&t[r]) {
                continue;
            }
            // The statement start decides the bound name.
            let mut j = k;
            let mut d = 0;
            while j > 0 {
                match t[j - 1].s.as_str() {
                    ")" | "]" | ">" => d += 1,
                    "(" | "[" | "<" if d > 0 => d -= 1,
                    ";" | "{" | "}" | "," | "(" | "[" if d == 0 => break,
                    _ => {}
                }
                j -= 1;
            }
            let name = if t[j].s == "let" {
                t[j + 1..k]
                    .iter()
                    .map(|x| x.s.as_str())
                    .find(|x| is_ident(x) && *x != "mut" && *x != "ref")
            } else {
                k.checked_sub(1)
                    .map(|p| t[p].s.as_str())
                    .filter(|x| is_ident(x))
            };
            if let Some(name) = name {
                if !is_rho(name) {
                    hit(k, &format!("ρ bound to `{name}`"));
                }
            }
        }
    }
    out
}

// ---------------------------------------------------------------- the walk

fn is_bit(s: &str) -> bool {
    BIT.contains(&s) || s.contains("rho1_debt")
}

fn rs_files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).expect("read_dir") {
        let p = e.expect("entry").path();
        if p.is_dir() {
            rs_files(&p, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            out.push(p);
        }
    }
}

fn rel(root: &Path, p: &Path) -> String {
    p.strip_prefix(root)
        .unwrap()
        .to_string_lossy()
        .replace('\\', "/")
}

#[derive(Default)]
struct Report {
    files: usize,
    /// (file, scope) → bit identifier count.
    bit: BTreeMap<(String, String), u32>,
    /// (file, scope) → form (a) findings as "line: what".
    rho: BTreeMap<(String, String), Vec<String>>,
    /// fn name → definition count, for the `RHO_ALLOWED` bodies.
    defs: BTreeMap<String, u32>,
}

fn scan(root: &Path) -> Report {
    let mut files = Vec::new();
    rs_files(root, &mut files);
    files.sort();
    let mut scans = Vec::new();
    let mut test_files: Vec<String> = Vec::new();
    for f in &files {
        let text = fs::read_to_string(f).expect("read").replace("\r\n", "\n");
        let fs_ = scope_tokens(&lex(&text));
        let r = rel(root, f);
        // Where a file's child modules live.
        let (dir, name) = r.rsplit_once('/').unwrap_or(("", r.as_str()));
        let base = if matches!(name, "mod.rs" | "lib.rs" | "main.rs") {
            if dir.is_empty() {
                String::new()
            } else {
                format!("{dir}/")
            }
        } else {
            format!("{}/", r.trim_end_matches(".rs"))
        };
        for m in &fs_.test_mods {
            test_files.push(format!("{base}{m}.rs"));
            test_files.push(format!("{base}{m}/"));
        }
        scans.push((r, fs_));
    }
    let mut rep = Report::default();
    for (r, fs_) in scans {
        let skipped = r == "tests.rs"
            || r.ends_with("/tests.rs")
            || test_files.iter().any(|t| {
                if t.ends_with('/') {
                    r.starts_with(t.as_str())
                } else {
                    r == *t
                }
            });
        if skipped {
            continue;
        }
        rep.files += 1;
        for (i, k) in fs_.toks.iter().enumerate() {
            if is_bit(&k.s) {
                *rep.bit.entry((r.clone(), k.scope.clone())).or_default() += 1;
            }
            if i > 0 && fs_.toks[i - 1].s == "fn" && RHO_ALLOWED.iter().any(|a| a.1 == k.s) {
                *rep.defs.entry(k.s.clone()).or_default() += 1;
            }
        }
        for (scope, line, what) in rho_findings(&fs_.toks) {
            if RHO_ALLOWED.iter().any(|a| a.0 == r && a.1 == scope) {
                continue;
            }
            rep.rho
                .entry((r.clone(), scope))
                .or_default()
                .push(format!("{line}: {what}"));
        }
    }
    rep
}

/// (file, fn) rows of Amendment 3's `rho1-debt-exception` block.
fn exception_rows(adr: &str) -> Vec<(String, String)> {
    let start = adr
        .find("<!-- rho1-debt-exception")
        .expect("rho1-debt-exception block in the ADR");
    let end = adr[start..]
        .find("<!-- /rho1-debt-exception")
        .expect("block end")
        + start;
    adr[start..end]
        .lines()
        .filter(|l| l.contains('|') && !l.contains("<!--"))
        .map(|l| {
            let c: Vec<&str> = l.split('|').map(str::trim).collect();
            (c[0].to_string(), c[1].to_string())
        })
        .collect()
}

#[test]
fn engine_source_has_no_unaccepted_rho_branch() {
    let manifest = Path::new(env!("CARGO_MANIFEST_DIR"));
    let src = manifest.join("src");
    let rep = scan(&src);
    assert!(
        rep.files >= 50,
        "walk visited only {} files under {}",
        rep.files,
        src.display()
    );

    // The accepted list is the ADR's, and it never grows.
    let adr = fs::read_to_string(manifest.parent().unwrap().join(ADR)).expect("read the ADR");
    let rows = exception_rows(&adr.replace("\r\n", "\n"));
    assert!(
        !rows.is_empty(),
        "parsed no row of the rho1-debt-exception block"
    );
    assert!(
        rows.len() <= EXCEPTION_ROWS_MAX,
        "the rho1-debt-exception block grew to {} rows: growing it needs a new ADR",
        rows.len()
    );
    for (file, scope, _, row, _) in ACCEPTED {
        assert!(
            rows.iter().any(|(f, r)| f == file && r == row),
            "ACCEPTED {file} {scope} maps to `{row}`, which is no row of the ADR's block"
        );
    }

    // Debt only shrinks.
    let debt_sum: u32 = DEBT.iter().map(|d| d.2).sum();
    assert!(
        DEBT.len() <= DEBT_ROWS_MAX && debt_sum <= DEBT_COUNT_MAX,
        "DEBT grew past its ceiling"
    );
    let rho_sum: u32 = RHO_DEBT.iter().map(|d| d.2).sum();
    assert!(
        rho_sum <= RHO_DEBT_COUNT_MAX,
        "RHO_DEBT grew past its ceiling"
    );

    for (name, n) in &rep.defs {
        assert!(
            *n <= 1,
            "`fn {name}` (an allowlisted ρ body) is defined {n} times"
        );
    }

    // Form (a).
    let mut want_rho: BTreeMap<(String, String), u32> = BTreeMap::new();
    for (f, s, n, _) in RHO_DEBT {
        *want_rho.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    let got_rho: BTreeMap<(String, String), u32> = rep
        .rho
        .iter()
        .map(|(k, v)| (k.clone(), v.len() as u32))
        .collect();
    let mut fails = Vec::new();
    if got_rho != want_rho {
        fails.push(format!(
            "form (a): a comparison or alias on ρ outside the accepted bodies.\nfound:\n{}\n\
             RHO_DEBT pins:\n{want_rho:?}",
            rep.rho
                .iter()
                .map(|((f, s), v)| format!("  {f} {s}: {}", v.join("; ")))
                .collect::<Vec<_>>()
                .join("\n")
        ));
    }

    // Form (b): the ratchet.
    let mut want: BTreeMap<(String, String), u32> = BTreeMap::new();
    for (f, s, n, _, _) in ACCEPTED {
        *want.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    for (f, s, n, _) in DEBT {
        *want.entry((f.to_string(), s.to_string())).or_default() += n;
    }
    if rep.bit != want {
        let mut diff = Vec::new();
        for k in want
            .keys()
            .chain(rep.bit.keys())
            .collect::<std::collections::BTreeSet<_>>()
        {
            let (w, g) = (
                want.get(k).copied().unwrap_or(0),
                rep.bit.get(k).copied().unwrap_or(0),
            );
            if w != g {
                diff.push(format!("  {} {}: table {w}, tree {g}", k.0, k.1));
            }
        }
        let table: Vec<String> = rep
            .bit
            .iter()
            .map(|((f, s), n)| format!("    (\"{f}\", \"{s}\", {n}, \"\"),"))
            .collect();
        fails.push(format!(
            "form (b): the bit's readers differ from ACCEPTED + DEBT. A new reader of a ρ-derived bit \
             fails; a removed one lowers its row in the same commit.\n{}\n\ntree counts:\n{}",
            diff.join("\n"),
            table.join("\n")
        ));
    }
    assert!(fails.is_empty(), "{}", fails.join("\n\n"));
}

#[test]
fn the_scan_is_not_vacuous() {
    // (file, source, expected (a) finding count). Nested, so recursion runs.
    let planted: &[(&str, &str, usize)] = &[
        ("a/f0.rs", "fn f(rho: f64) -> bool { rho == 1.0 }", 1),
        ("a/f1.rs", "fn f(rho: f64) { if rho < 1.0 {} }", 1),
        ("a/f2.rs", "fn f(c: &C) { let reliable = c.contract_rho >= 1.0; }", 1),
        ("a/f3.rs", "fn f(c: &C) { if 1.0 > c.window_rho {} }", 1),
        ("a/f4.rs", "fn f(c: &C) { let r = c.window_rho; if r < 1.0 {} }", 1),
        ("a/f5.rs", "fn f(rho: f64) { if (1.0 - rho) * 3.0 > 0.5 {} }", 1),
        ("a/f6.rs", "fn f(rho: f64) { match rho.partial_cmp(&1.0) { _ => {} } }", 2),
        ("a/f7.rs", "fn f(rho: f64) { let _ = rho.total_cmp(&1.0); }", 1),
        ("a/f8.rs", "fn f(peer_rho: f64) -> bool { peer_rho.lt(&1.0) }", 1),
        ("a/f9.rs", "fn f(c: &C) -> S { S { r: c.recv_rho } }", 1),
        ("a/f10.rs", "fn f(rho: f64) -> u8 { if rho.clamp(0.0, 1.0) != 1.0 { 1 } else { 0 } }", 1),
        // Allowlisted bodies compare freely.
        ("config.rs", "fn check_window_rho(rho: f64) -> bool { !(rho > 0.0 && rho <= 1.0) }", 0),
        ("net/rho_debt.rs", "pub(crate) fn rho1_debt_bit(rho: f64) -> bool { rho >= 1.0 }", 0),
        // Clean: continuous use, look-alikes, comments, strings, generics.
        (
            "a/clean.rs",
            "struct P { window_rho: Option<f64>, v: Vec<Vec<f64>> }\n\
             fn g<'a>(x: &'a str, rho: f64, rho_heal: f64, bar: f64) -> f64 {\n\
                 // if rho < 1.0 { }\n\
                 /* rho == 1.0 /* nested */ */\n\
                 let _s = \"rho < 1.0\"; let _r = r#\"rho >= 1\"#; let _c = '<';\n\
                 let rho = rho.clamp(0.0, 1.0); let contract_rho = rho;\n\
                 tracing::info!(rho = contract_rho);\n\
                 let p = P { window_rho: Some(contract_rho), v: Vec::<Vec<f64>>::new() };\n\
                 if rho_heal <= bar {}\n\
                 (1.0 - rho) * bar + rho * x.len() as f64\n\
             }\n",
            0,
        ),
        // A test module and a test-only file are skipped; their sibling is not.
        ("a/m.rs", "#[cfg(test)]\nmod t;\n#[cfg(all(test, unix))]\nmod inl { fn h(rho: f64) -> bool { rho < 1.0 } }\nfn k(rho: f64) -> bool { rho < 1.0 }\n", 1),
        ("a/m/t.rs", "fn h(rho: f64) -> bool { rho < 1.0 }", 0),
        ("tests.rs", "fn h(rho: f64) -> bool { rho < 1.0 }", 0),
    ];
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join("rho_deny_fixture");
    let _ = fs::remove_dir_all(&root);
    for (f, code, _) in planted {
        let p = root.join(f);
        fs::create_dir_all(p.parent().unwrap()).unwrap();
        fs::write(p, code).unwrap();
    }
    let rep = scan(&root);
    assert_eq!(
        rep.files,
        planted.len() - 2,
        "the walk must visit every non-test fixture file"
    );
    for (f, code, want) in planted {
        let got: usize = rep
            .rho
            .iter()
            .filter(|((rf, _), _)| rf == f)
            .map(|(_, v)| v.len())
            .sum();
        assert_eq!(got, *want, "{f}: {code:?} -> {:?}", rep.rho);
    }
    let _ = fs::remove_dir_all(&root);

    // The ratchet attributes every bit identifier to its scope.
    let root = Path::new(env!("CARGO_TARGET_TMPDIR")).join("rho_deny_bit_fixture");
    let _ = fs::remove_dir_all(&root);
    fs::create_dir_all(root.join("net")).unwrap();
    fs::write(
        root.join("net/x.rs"),
        "pub struct Buf { reliable: bool, n: u8 }\n\
         pub struct T(bool, u8);\n\
         impl Buf {\n\
             pub fn new_reliable() -> Self { Self { reliable: true, n: 0 } }\n\
             fn push(&mut self) { if !self.reliable { self.n += 1; } }\n\
         }\n\
         macro_rules! clamp { ($reliable:expr) => { if $reliable { 1 } else { 0 } }; }\n\
         fn run(window_reliable: bool) {\n\
             let recv_shed_on = !window_reliable; // reliable in a comment\n\
             let _s = \"reliable\";\n\
             fn inner(shed_on: bool) -> bool { shed_on }\n\
             let rho1_debt = recv_shed_on; let _ = (inner(rho1_debt), clamp!(rho1_debt));\n\
         }\n\
         #[cfg(test)]\nmod tests { fn t() { let reliable = true; } }\n",
    )
    .unwrap();
    let rep = scan(&root);
    let got: Vec<(String, u32)> = rep.bit.iter().map(|((_, s), n)| (s.clone(), *n)).collect();
    let want: Vec<(String, u32)> = [
        ("Buf", 1),
        ("clamp!", 2),
        ("inner", 2),
        ("new_reliable", 2),
        ("push", 1),
        ("run", 7),
    ]
    .iter()
    .map(|(s, n)| (s.to_string(), *n))
    .collect();
    assert_eq!(got, want, "bit attribution");
    let _ = fs::remove_dir_all(&root);
}
