(registration block of the leg-rejoin guard's own session offbulk-2 (stage E at rho < 1), flip amendment applied: BASE = default-flip, CAND = rejoin-on-flip; a copy of rejoin_a_reg.md with `extensions E`. Session offbulk-1 (G, A, R, P, M) runs from rejoin_a_reg.md. test_offbulk_rejoin.py parses it as it stands.)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: leg-rejoin rejoin-on-flip 17c10fbeaad4aa678aa2d70cc5500796243a0724; fixes: -; ledger rows: -; default-off arm: no
- BASE: default-flip accbe909aa9820ae9366d287c2c62941aeb38636 (the flipped default, merge parent); CAND: 17c10fbeaad4aa678aa2d70cc5500796243a0724; engine tree: 327ffd314ec0cb8230a82fbfc84f46e417656501
- Changed law: none (identity: the rejoin machinery is idle on a link that never goes dark); no law ships, so no formula (CLAUDE.md formula-first: not applicable)
- Law gauge: token none (identity); "ran" condition present on each arm; direction CAND vs BASE none; BASE reading if the law is new none
- Bounds in the closure: none
- Stages: core A, R, P, M; extensions E
- Headroom (rule 16): identity, not read
- Trade clauses: none
- Decision readouts: none
- Absolute clauses: held cells at this date none (identity); fixes an owed input? no
- Seat strings: BASE forbids [RJ], rj_bytes; CAND needs [RJ], rj_bytes
- Idle witness: CAND rows print no `[RJ]` line or one with deaths:0 attempts:0 (the machinery stays idle on a link that does not go dark); reported, not a verdict
- Order: randomised 20261204
- Null: exact
- Budget: session offbulk-2 = stage E alone (c2, Realtime, evicting RWM_C_RELIABLE=0, paced 35 Mbit/s, B against C): 12 + 12 rows at 65 s = 1560 s, installs 260 s = 1820 s, up to 4 replacements one row each (a 65 s row plus its install), about 0.7 h; LD_HARD +4.5 h (the form's offset for every plan); sessions 1
- Seeds 42, 7 (confirmation 43, 8); 12 + 12 per cell; N_PERM 10 000; seed 4141
