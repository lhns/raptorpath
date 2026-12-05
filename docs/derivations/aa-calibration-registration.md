# A/A calibration registration (S against S; docs: tools/l1/aa_calibration_plan.md)

## Off-Bulk guard (form: docs/derivations/guard-offbulk.md, offbulk-v2)
- Variant: identity; change: loss-feed-local-drops 2f473d8332af59efa3742a0d6a134457e486dc46; fixes: model-fix-inflight-count; ledger rows: E15; default-off arm: no
- BASE: main 2f473d8332af59efa3742a0d6a134457e486dc46 (merge base); STACK-1: 2f473d8332af59efa3742a0d6a134457e486dc46; CAND: 2f473d8332af59efa3742a0d6a134457e486dc46; engine tree: 559a483be2c9517843c51329870d903456affd43
- Batch members: inflight-fix: token ifd= ran > 0 direction up | lossfeed-build: token ldm<i>= field 2 ran > 0 direction up on C fixes T-window
- Changed law: none (identity: every seat is the S build); formula in the paper at section 1
- Law gauge: token ifd= (post-bound value); "ran" condition > 0 on each arm; direction CAND vs BASE none; BASE reading if the law is new -
- Stages: core A, R, P, M; extensions E, C; C cells c2-100, c8-100
- Trade clauses: none
- Absolute clauses: held cells at this date A c8 (E06), L (rate-defect-loss-feed-low-rate); fixes an owed input? no
