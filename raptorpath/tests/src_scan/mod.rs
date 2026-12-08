//! The engine-source scanner shared by the deny tests (`rho_deny_list.rs`,
//! `hint_deny_list.rs`): a Rust lexer that drops comments and literals, the
//! attribution of each token to its enclosing fn, struct, enum or macro, the
//! operand ranges of a comparison, and the walk over the non-test files.
//! Moved out of `rho_deny_list.rs` unchanged; each test keeps its own fixture
//! test of the parts it reads.
#![allow(dead_code)]

use std::fs;
use std::path::{Path, PathBuf};
// ---------------------------------------------------------------- lexer

#[derive(Clone, Debug)]
pub struct Tok {
    pub s: String,
    pub line: usize,
}

pub fn is_ident_start(c: char) -> bool {
    c.is_alphabetic() || c == '_'
}

pub fn is_ident(s: &str) -> bool {
    s.chars().next().is_some_and(is_ident_start)
}

pub const PUNCT3: &[&str] = &["..=", "...", "<<=", ">>="];
pub const PUNCT2: &[&str] = &[
    "::", "->", "=>", "==", "!=", "<=", ">=", "&&", "||", "+=", "-=", "*=", "/=", "%=", "^=", "&=",
    "|=", "<<", ">>", "..",
];

/// Tokens of `src` with comments dropped and every string or char literal
/// replaced by a `""` token, so neither can trip the scan.
pub fn lex(src: &str) -> Vec<Tok> {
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
pub struct Kept {
    pub s: String,
    pub line: usize,
    pub scope: String,
}

/// One file: its kept tokens and the names of its `#[cfg(test)] mod x;`.
pub struct FileScan {
    pub toks: Vec<Kept>,
    pub test_mods: Vec<String>,
}

pub fn is_test_cfg(attr: &[Tok]) -> bool {
    attr.first().is_some_and(|t| t.s == "cfg")
        && attr.iter().any(|t| t.s == "test")
        && !attr.iter().any(|t| t.s == "not")
}

/// Drops `#[cfg(test)]` items and attributes each other token to its scope.
pub fn scope_tokens(toks: &[Tok]) -> FileScan {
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


// ---------------------------------------------------------------- operands

pub const CMP: &[&str] = &["<", "<=", ">", ">=", "==", "!="];
pub const ORDER_METHODS: &[&str] = &[
    "partial_cmp",
    "total_cmp",
    "lt",
    "le",
    "gt",
    "ge",
    "eq",
    "ne",
];
pub const BOUNDARY: &[&str] = &[
    ";", ",", "{", "}", "=", "=>", "&&", "||", "if", "while", "return", "let", "match", "else",
    ":", "in", "+=", "-=", "*=", "/=", "|=", "&=", "->", "break",
];

/// Indices of `<`/`>` that are generic brackets, not comparisons.
pub fn generic_brackets(t: &[Kept]) -> Vec<bool> {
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


/// Token range of the operand left of `k` (exclusive).
pub fn left_operand(t: &[Kept], g: &[bool], k: usize) -> std::ops::Range<usize> {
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
pub fn right_operand(t: &[Kept], g: &[bool], k: usize) -> std::ops::Range<usize> {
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
pub fn value_after(t: &[Kept], k: usize) -> std::ops::Range<usize> {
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


// ---------------------------------------------------------------- the walk

pub fn rs_files(dir: &Path, out: &mut Vec<PathBuf>) {
    for e in fs::read_dir(dir).expect("read_dir") {
        let p = e.expect("entry").path();
        if p.is_dir() {
            rs_files(&p, out);
        } else if p.extension().is_some_and(|x| x == "rs") {
            out.push(p);
        }
    }
}

pub fn rel(root: &Path, p: &Path) -> String {
    p.strip_prefix(root)
        .unwrap()
        .to_string_lossy()
        .replace('\\', "/")
}


/// The non-test `.rs` files under `root`, scanned, by path relative to it.
/// Skipped: `tests.rs` files and the files of `#[cfg(test)] mod x;`.
pub fn walk(root: &Path) -> Vec<(String, FileScan)> {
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
    scans
        .into_iter()
        .filter(|(r, _)| {
            !(r == "tests.rs"
                || r.ends_with("/tests.rs")
                || test_files.iter().any(|t| {
                    if t.ends_with('/') {
                        r.starts_with(t.as_str())
                    } else {
                        r == t
                    }
                }))
        })
        .collect()
}
