(placeholder registration of session A of the leg-rejoin guard: the registration owner replaces every PLACEHOLDER and commits it as docs/derivations/rejoin-vm-guard-registration.md's block before VM contact. test_offbulk_rejoin.py parses it as it stands.)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: leg-rejoin PLACEHOLDER-branch aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; fixes: -; ledger rows: -; default-off arm: no
- BASE: main bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb (merge base); CAND: aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa; engine tree: PLACEHOLDER-tree
- Changed law: none (identity: the rejoin machinery is idle on a link that never goes dark); formula in the paper at PLACEHOLDER (CLAUDE.md formula-first)
- Law gauge: token none (identity); "ran" condition present on each arm; direction CAND vs BASE none; BASE reading if the law is new none
- Bounds in the closure: none
- Stages: core A, R, P, M; extensions none
- Headroom (rule 16): PLACEHOLDER per cell (identity: not read)
- Trade clauses: none
- Decision readouts: none
- Absolute clauses: held cells at this date PLACEHOLDER; fixes an owed input? no
- Seat strings: BASE forbids [RJ], rj_bytes; CAND needs [RJ], rj_bytes
- Idle witness: CAND rows print no `[RJ]` line or one with deaths:0 attempts:0 (the machinery stays idle on a link that does not go dark); reported, not a verdict
- Order: randomised 20261204
- Null: exact
- Budget: rows per stage from section 7; worst case 15000 s; LD_HARD +4.5 h; sessions 1
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141
