#!/bin/bash
# THE LOOP-TIME DIAGNOSTIC (docs/status.md §23 follow-up; paper §6.1 "The law
# is fed by its own output"). Derived from anchordiag_battery.sh. ONE binary
# (main + the RWM_LOOPDIAG instrument, built fresh).
#
#   sudo env LD_BIN=<bin> LD_SHA=<sha256> LD_OUTDIR=<dir> LD_TAG=<tag> \
#     [LD_SMOKE=1] bash loopdiag_battery.sh
#
# Per path and per 250 ms [DIAG] window, [LOOPDIAG] prints the echo-RTT loop
# time (min/p10/p50), Copa's RTprop/jitter/srtt, the delivered rate and quinn's
# own BBR pacing rate side by side.
# Arms: MAIN (no arm env), S<n> (RWM_STORE=<n>).
# PLAN (46 invocations; the smoke is 2), blocks (seed,rep) = (42,1) (7,1) (42,2):
#   per block: c1s-400 MAIN, c2-100 MAIN; then the c1s-400 store sweep
#   n in {192,256,384,512,768,1024,1536,2048} (ascending on even blocks,
#   descending on odd); then, blocks 0 and 1 only, the c2-100 sweep
#   n in {64,96,128,192,256,384,512,1024} (same direction rule).
#   3 x (2 + 8) + 2 x 8 = 46.
# PLAN 27 (LD_PLAN=27, status section 27; plan 24 above is the default and unchanged):
#   arms DEF<n> = shipped defaults + RWM_STORE=<n>; BRS<n> = RWM_QUIC_CC=bbr_rs
#   (the in-tree burst-robust BBR, src/transport/bbr_rs.rs) + RWM_STORE=<n>.
#   Two blocks (seed,rep) = (42,1) (7,1); per block, cells c2-100, c1s-400, c8-100,
#   c1d-400 in that order; per cell the DEF sweep and the BRS sweep (DEF first on
#   even blocks, BRS first on odd), each ascending on even blocks, descending on odd.
#   grids: c1s 192..2048, c2 64..1024, c1d 384..4096, c8 128..2048 (8 each).
#   2 x 4 x 2 x 8 = 128 invocations; the smoke is 2 (c2-100 BRS192, c8-100 DEF512).
# PLAN 29 (LD_PLAN=29, the power store law; plans 24 and 27 unchanged):
#   arms MAIN (no arm env), PWR (RWM_STORE_LAW=power), KNEE (RWM_STORE=<the cell's knee>:
#   c2-100 192, c1s-400 1024, c1d-400 768, c8-100 384). Three blocks (seed,rep) = (42,1) (7,1) (42,2);
#   per block the cells c2-100, c1s-400, c8-100, c1d-400, each running the three arms in an order
#   rotated by block (MAIN,PWR,KNEE / PWR,KNEE,MAIN / KNEE,MAIN,PWR). 3 x 4 x 3 = 36 invocations;
#   the smoke is 2 (c2-100 PWR s42, c1s-400 PWR s42). The plan table lives in loopdiag_parse.py
#   (`plan29 [smoke]`, one `cell arm seed rep knee` line per row); this script only executes it.
# PLAN 34 (LD_PLAN=34, status section 34; earlier plans unchanged): arms DEF<n> only
#   (shipped substrate BBR + RWM_STORE=<n>), RWM_RDIAG=1 added on every row. Cells c1s-400
#   {256..2048} and c1d-400 {384..2048}; blocks (42,1) (7,1) (42,2), c1s first and ascending on
#   even blocks, c1d first and descending on odd. 39 invocations; the smoke is 2 (c1s-400 DEF384,
#   c1d-400 DEF768). The table is loopdiag_parse.py `plan34 [smoke]`.
# PLAN 36 (LD_PLAN=36, status section 36 + amendments 1-2; earlier plans unchanged): main's binary, which has no
#   [LOOPDIAG]/[ACKDIAG], so neither is requested or required. Arms CAP<n> (RWM_STORE=<n> + a tcpdump per data leg,
#   RWM_PCAP_DIR) and NOCAP<n> (RWM_STORE=<n>, no capture). RWM_GEN=0 RWM_DIAG=1 RWM_PERF_TIMEOUT_S=300. Pcaps go to
#   $LD_OUTDIR/pcap/<row>/ (tmpfs); after each row loopdiag_parse.py (-> disp36.py) scores them, writes the kept per-skb
#   tables to $LD_OUTDIR/tables/, and the pcaps are deleted. 58 invocations; the smoke is 2 (c1s-400 CAP256,
#   c8-100 CAP128). The table is `loopdiag_parse.py plan36 [smoke]` (disp36.plan36).
# PLAN 38 (LD_PLAN=38, status section 38 + amendments 1-3; earlier plans unchanged): the wire-clocked placement base.
#   One binary, arms MAIN (RWM_PLACE_WIRE unset) and WIRE (RWM_PLACE_WIRE=1); cells (c1s, c2 default; c1d, c8 default;
#   c1d RWM_STORE=1536; c8 RWM_STORE=192/256/512). RWM_RTOBS=1 RWM_RDIAG=1 RWM_GEN=0 RWM_DIAG=1 RWM_PERF_TIMEOUT_S=150; the
#   env -u list also withholds RWM_PLACE_WIRE and RWM_TEST_PLACE_HOLD. 96 invocations (6 blocks x 8 cells x 2 arms); the
#   smoke is 2 (c8-100 RWM_STORE=256, MAIN and WIRE). The table is `place38_parse.py plan [smoke]`
#   (`cell store arm seed rep` per line); rows are parsed by place38_parse.py (P38ROW lines).
# PLAN 41 (LD_PLAN=41, status section 41): plan 38 unchanged plus the arm BASE, main's own binary (4926822, built fresh in its own
#   tree and target dir; LD_BIN_BASE / LD_SHA_BASE, installed as .../bin-base/raptorpath so pgrep -x raptorpath still matches) at
#   c1s-400 and c1d-400 default, interleaved into the same blocks (place38_parse.py plan41). BASE has no RWM_PLACE_WIRE and no w_*
#   gauges; its rows run the same env as MAIN. Each row also records procs_running and io full avg10 before and after.
# PLAN 43 (LD_PLAN=43, status section 43 + amendments 1-2): the oracle store law in closed loop (diagnostic arm, run43's binary).
#   Arms MAIN (the shipped law; RWM_ORACLE_DIAG=1 + the L list = the sampler and the counterfactual ask as a readout),
#   SL (RWM_STORE_LAW=oracle) and SH (SL + RWM_ORACLE_HOLD=<H>:15). Cells c2-100 (600 MB, L 9773, H 1536) and c1s-400
#   (5 GB, L 97733, H 2048): the size is this plan's, the names keep their scenario. Every arm runs RWM_GEN=0 RWM_DIAG=1
#   RWM_ORACLE_DIAG=1 RWM_PERF_TIMEOUT_S=200; the env -u list also withholds RWM_ORACLE_*. Amendment 2 adds two reported-only
#   c2-100 start-low arms: SL-B0 (SL + RWM_ORACLE_BRAKE_OFFSET_US=2470) and SL-G12 (SL + RWM_ORACLE_GAIN=1.2). 24 scored
#   invocations (3 blocks x (2 cells x 3 arms + 2 extra arms); a perf timeout is a DNF row, rc 0, not ABORT-RC) + the smoke
#   (2: c2-100 SH, c1s-400 SL, full size) = 26 invocations, about 35 min at ~75 s each (worst case 26 x 215 s = 93 min, inside LD_HARD).
#   The table is `place43_parse.py plan [smoke]` (`cell arm seed rep` per line); rows are parsed by place43_parse.py (P43ROW lines).
# PLAN 43b (LD_PLAN=43b, status 43b): the gain <= 1 + additive-time law at c2 from both starts, built on plan 43's code. Arms MAIN,
#   SL-T (RWM_STORE_LAW=oracle, RWM_ORACLE_GAIN=<G>, RWM_ORACLE_BRAKE_OFFSET_US=<tau>) and SH-T (the same + RWM_ORACLE_HOLD=1536:15), c2-100,
#   600 MB, 3 rows per arm (seeds 42 / 7 / 42), interleaved; the smoke is 2 (c2-100 SH-T, SL-T). G and tau are the plan variables G43B /
#   TAU43B_US (and the band BAND43B) in place43_parse.py: unset by default, and the battery REFUSES to launch while any is unset
#   (ABORT-PLAN43B-UNSET); an amendment sets them. The binary must be §43's (sha94959c05...): any other is ABORT-SHA. The table is
#   `place43_parse.py plan43b [smoke]`; rows are P43ROW lines parsed by place43_parse.py under LD_PLAN=43b.
# PLAN 46 (LD_PLAN=46, status section 46 + amendment 1): the path-event test. Two binaries: BASE = main 4926822 (LD_BIN_BASE /
#   LD_SHA_BASE, the old price) and CAND = the merge-candidate build (LD_BIN / LD_SHA, the new price; neither carries RWM_PLACE_WIRE).
#   Each row runs perf_rwm_c.sh with RWM_EVENT=<leg>:<delta_ms> (the event injector, event_inject.py): the hit leg's one-way delay
#   steps up at transfer start + 5 s and is restored 2 s later. Cells c8-500 (c2/c3, 500 MB) and c1d-3500. The smoke is the two
#   check rows (BASE at SLOW-HIT, CAND at FAST-HIT; RWM_EVENT_QDISC=1 adds the qdisc captures); the battery is the 22 other rows
#   (16 scored, 4 at +500 ms, 2 c1d). Table: `place46_parse.py plan [smoke]` (`cell store arm seed rep variant`); rows P46ROW.
# Launched by loopdiag_run_all.sh (the envelope, which holds both VM locks).
set -uo pipefail
[ "$(id -u)" -eq 0 ] || { echo "must be root"; exit 1; }
HERE="$(cd "$(dirname "$0")" && pwd)"
cd "$HERE" || { echo "ABORT-CD $HERE"; exit 3; }
source ./lib_battery.sh
declare -F crlf_guard >/dev/null || { echo "ABORT-LIB lib_battery.sh did not load"; exit 3; }
crlf_guard plan68.py s68_report.py test_harness68.py test_s68.py
crlf_guard plan69.py s69_score.py s69_report.py test_plan69.py loopdiag_p69.sh
crlf_guard scrub_env.txt plan_offbulk.py s_offbulk.py offbulk_family.py offbulk_stats.py offbulk_rows.py offbulk_gauge.py offbulk_guard.py offbulk_c.py truth_check.py guard_stages.py tcount.py wire_sample.sh offbulk_windows.py      # the off-Bulk guard
crlf_guard lib.sh lib_battery.sh loopdiag_battery.sh loopdiag_parse.py anchordiag_parse.py stage3_parse.py \
    storelaw_parse.py disp36.py disp40.py place38_parse.py place41b_score.py bbr48_score.py test_bbr48_parse.py tail52_score.py test_tail52.py snap53_score.py test_snap53.py pool54_score.py test_pool54.py pool56_score.py test_pool56.py pool57_score.py test_pool57.py mbar59_score.py test_mbar59.py plan60.py s60_score.py test_s60.py plan61.py s61_score.py test_s61.py test_harness61.py plan62.py s62_score.py test_s62.py test_harness62.py place43_parse.py place46_parse.py event_inject.py test_guard_v2.py perf_rwm_c.sh topo.sh topo_dual.sh l1common.py plan64.py rt64_score.py framing64.py s65_score.py plan51e.py s51e_score.py plan51.py s51_score.py test_s51e.py test_s51.py plan63.py test_harness63.py test_harness51.py plan67.py s67_score.py s67_fixtures.py test_s67.py test_harness67.py tun67_battery.sh loopdiag_p67.sh repeat67_run.sh binid67_run.sh lockcheck67.sh plan70.py s70_score.py test_harness70.py
crlf_guard plan_rejoin.py s_rejoin.py s_rejoin_r.py test_s_rejoin_r.py stub_rows_rejoin.py test_plan_rejoin.py test_s_rejoin.py blackout_inject.py test_blackout_inject.py loopdiag_rejoin.sh      # leg-rejoin guard
crlf_guard plan_brake_dial.py s_brake_dial.py stub_rows_brake_dial.py test_plan_brake_dial.py test_s_brake_dial.py loopdiag_brake_dial.sh      # brake-dial guard

BIN="${LD_BIN:?LD_BIN}"
WANT="${LD_SHA:?LD_SHA}"
OUTDIR="${LD_OUTDIR:?LD_OUTDIR}"
TAG="${LD_TAG:-ld}"
TRIES="${LD_BRINGUP_TRIES:-2}"
PLAN="${LD_PLAN:-24}"
# Test seams (test_stubrun.py runs the launch path against stubs); on the VM none is set and the defaults are the real paths.
DEVSHM="${LD_DEVSHM:-/dev/shm}"; PROCFS="${LD_PROCFS:-/proc}"
# TMPD: where the driver's per-row logs live. perf_rwm_c.sh itself writes /tmp, so a real run never sets it; only a stub driver may.
TMPD="${LD_TMPD:-/tmp}"
P61=0; case "$PLAN" in 61a|61b) P61=1 ;; esac      # status 61 (the c3 sweep): single-seat like plan 60, its own tables (plan61.py)
P62=0; case "$PLAN" in 62r0|62a) P62=1 ;; esac      # status 62 (c3 at jitter 0): plan 61's shape, its own tables (plan62.py)
P67=0; case "$PLAN" in 67a|67r|67p|67o|67d) P67=1 ;; esac      # status 67 (VM batch 1): stages A / R1 / R2 / the pool block / the dump twins (stage G is plan 41d with LD_WITNESS67, stage T is tun67_battery.sh)
P69=0; case "$PLAN" in 69bk|69ba|69brt|69bl|69bp|69cz|69cd|69cc) P69=1 ;; esac
OB=0; case "$PLAN" in obA|obR|obP|obM|obQ|obL|obE|obC|obD|obTF|obTH|obBL) OB=1; P69=1 ;; esac      # the off-Bulk guard's stages (plan_offbulk.py, s_offbulk.py): the plan-69 row path with their own tables and parser
P69PY=./plan69.py; P69SC=./s69_score.py; P69STR=./plan69.py
[ "$OB" != 1 ] || { P69PY=./plan_offbulk.py; P69SC=./s_offbulk.py; }
SK=0; case "$PLAN" in stG|stC|stA|stR|stP|stM|stL|stDB|stDR) SK=1; P69=1 ;; esac      # the stack promotion guard's stages (plan_stack.py, s_stack.py): the plan-69 row path with their own tables and parser
[ "$SK" != 1 ] || { P69PY=./plan_stack.py; P69SC=./s_stack.py; P69STR=./plan_stack.py; }
[ "${LD_OB:-}" = 1 ] && [ -n "${LD_OB_REG:-}" ] && P69STR=./plan_offbulk.py      # the off-Bulk guard: its stages and its plan-41d stage G read the seat strings from the registration
# status 69 (the hand-off gate, step 2): stages K / A / RT / L / P of session 69b (stages G1 / G2 are plan 41d with LD_WITNESS69); plan 69c (reg-bbrrs-alone.md): 69cz = G3's Z rows (run inside G3's own battery run, see run_one), 69cd = stage D, 69cc = stage C
P69C=0; case "$PLAN" in 69cz|69cd|69cc) P69C=1 ;; esac      # plan 69c's own battery plans (G3 is plan 41d with LD_WITNESS69=g3: P69C is set below)
# Leg-rejoin guard (plan_rejoin.py, s_rejoin.py, s_rejoin_r.py, loopdiag_rejoin.sh): one stage per launch, LD_PLAN = rjR | rjO2 | rjO2s | rjO1s | rjO1h | rjO1v (rjO*: RWM_BLACKOUT rows; rjR: Realtime goodput rows, no blackout; three seats B / M / S, LD_SEATSRJ).
PRJ=0; case "$PLAN" in rjR|rjO2|rjO2s|rjO1s|rjO1h|rjO1v) PRJ=1 ;; esac
# Brake-dial guard (plan_brake_dial.py, s_brake_dial.py, loopdiag_brake_dial.sh): the rejoin battery path (PRJ) with its own plan module, row parser and tables; LD_PLAN = bdIA | bdIR | bdMA | bdMR | bdIrho; seats B / P / S (LD_SEATSRJ), no blackout.
PBD=0; case "$PLAN" in bdIA|bdIR|bdMA|bdMR|bdIrho) PBD=1; PRJ=1 ;; esac
RJPY=./plan_rejoin.py; RJSC=./s_rejoin.py; [ "$PBD" != 1 ] || { RJPY=./plan_brake_dial.py; RJSC=./s_brake_dial.py; }      # the PRJ path below reads its tables, seats and row parser through these two
{ [ "$P61" = 1 ] || [ "$P62" = 1 ] || [ "$P67" = 1 ] || [ "$P69" = 1 ] || [ "$PRJ" = 1 ] || [ "$PLAN" = "obG" ] || [ "$PLAN" = "g41c" ]; } || case "$PLAN" in 60a|60b|59|57a|57b|56|41d|51|51e|24|27|29|34|36|38|40|41|41b|41c|43|43b|68|68r|68s|68t|68u|68v|70a|46|48|52|53|54b|63|64|65) ;; *) echo "ABORT-PLAN LD_PLAN=$PLAN (69bk|69ba|69brt|69bl|69bp|69cz|69cd|69cc|stG|stC|stA|stR|stP|stM|stL|stDB|stDR|68|68r|68s|68t|68u|68v|67a|67r|67p|67o|67d|62r0|62a|61a|61b|60a|60b|59|57a|57b|56|41d|51|51e|24|27|29|34|36|38|40|41|41b|41c|43|43b|70a|46|48|52|53|54b|63|64|65)"; exit 3 ;; esac
# ADR-0086 machine table: which machine each plan's rows run, by PLAN ID ONLY (no session env selects an entry: the stage-G use of 41d inside the off-Bulk guard is its own id, obG). A `legacy` plan pins quinn BBR and no
# gate (every plan that predates the flip: the stack, plan-68/69 plans too). A `new` plan pins NOTHING: its rows run the shipped default (bbr_rs + the hand-off gate), the scrub below unsets RWM_QUIC_CC / RWM_HOFF_GATE so
# a shell value cannot reach it, and machine_witness.py proves from the row's [GATES] / controller echo that the row ran the flipped machine; the scorers read the same echo and void a row that disagrees.
# The pins sit before the arm env, so an arm's own value (BRS / RP / CAND set RWM_QUIC_CC=bbr_rs; the rejoin stage R's BL / SL arms set the legacy pair at a `new` plan) still wins and the witness expects that arm value.
# `legacy` plans need a seat built from the archive tag archive/bl-machine (the BL machine is gone from the engine, ADR-0090); their rows void on the machine witness otherwise.
# A plan not listed aborts: a new plan must declare its machine before it runs. rjT is the leg-rejoin stage T (tun_rj_battery.sh, not a battery plan): listed so its plan id names its machine.
case "$PLAN" in
  67a|67r|67p|67o|67d|62r0|62a|61a|61b|60a|60b|59|57a|57b|56|51|51e|24|27|29|34|36|38|40|41|41b|41c|41d|43|43b|70a|46|48|52|53|54b|63|64|65|68|68r|68s|68t|68u|68v|69bk|69ba|69brt|69bl|69bp|69cz|69cd|69cc|stG|stC|stA|stR|stP|stM|stL|stDB|stDR) MACHINE=legacy; MACHINE_ENV=(RWM_QUIC_CC=bbr RWM_HOFF_GATE=0) ;;
  rjR|rjO2|rjO2s|rjO1s|rjO1h|rjO1v|rjT|obA|obR|obP|obM|obQ|obL|obE|obC|obD|obTF|obTH|obBL|obG|g41c) MACHINE=new; MACHINE_ENV=() ;;  # the leg-rejoin guard (rj*; rjR's BL / SL arms carry their own legacy pair) and the off-Bulk guard stages (ob*, stage G = obG: plan 41d's code under the flipped default) run the shipped default
  bdIA|bdIR|bdMA|bdMR|bdIrho) MACHINE=new; MACHINE_ENV=() ;;  # the brake-dial guard: every arm runs the shipped default (bbr_rs + the gate); the arms differ in the binary and in RWM_DELTA / RWM_C_RELIABLE only
  *) echo "ABORT-PLAN LD_PLAN=$PLAN has no declared machine (MACHINE table, loopdiag_battery.sh)"; exit 3 ;;
esac
# obG is plan 41d's stage (hint=bulk, LD_WITNESS69=g2) run by the off-Bulk envelope: everything below sees plan 41d (as plans 54 and 64 do), the machine above was chosen by the id. LD_PLAN is re-exported as 41d for the row driver.
[ "$PLAN" = "obG" ] && { PLAN=41d; LD_OB=1; export LD_PLAN=41d LD_OB; }
# g41c is plan 41c (the status-41c merge guard) on the shipped machine: its own id, `new`, no pin. The id `41c` stays `legacy` (history: BASE and CAND both ran quinn BBR with no gate); a guard for an engine change on
# today's tree uses g41c, which measures the shipped machine, not the legacy BL machine the old id pinned (ADR-0086).
[ "$PLAN" = "g41c" ] && { PLAN=41c; export LD_PLAN=41c; }
# Plans 43 and 43b share the oracle code path (P43=1).
P43=0; { [ "$PLAN" = "43" ] || [ "$PLAN" = "43b" ]; } && P43=1
# Plan 43b: the plan variables must be set (an amendment sets them); unset = nothing is run.
G43B=""; TAU43B=""
if [ "$PLAN" = "43b" ]; then
  P43B_VARS="$(python3 ./place43_parse.py vars43b)" || { echo "ABORT-PLAN43B-UNSET G43B / TAU43B_US / BAND43B are unset: nothing was run"; exit 3; }
  read -r G43B TAU43B <<< "$P43B_VARS"
  [ -n "$G43B" ] && [ -n "$TAU43B" ] || { echo "ABORT-PLAN43B-UNSET empty plan variables"; exit 3; }
fi
SHA43="94959c05ec9898b4deaea53f815b60d8ba1d9636030f3959bea259d79c1dc008"
P46=0; [ "$PLAN" = "46" ] && P46=1
# Plan 41c (status 47) is the status-41b guard on the merge candidate: BASE (main 4926822) against CAND, no WIRE arm. PCAND=1 marks the
# plans whose LD_BIN is the promoted candidate build (it must not carry RWM_PLACE_WIRE).
PCAND=0; { [ "$PLAN" = "46" ] || [ "$PLAN" = "41c" ]; } && PCAND=1
[ "$PLAN" = "41d" ] && PCAND=1
# Plans 38, 41 and 41b share everything but the BASE arm (P38=1 is "the place-wire battery"; P41=1 has the BASE binary).
P38=0; { [ "$PLAN" = "38" ] || [ "$PLAN" = "41" ] || [ "$PLAN" = "41b" ] || [ "$PLAN" = "41c" ]; } && P38=1
P41=0; { [ "$PLAN" = "41" ] || [ "$PLAN" = "41b" ] || [ "$PLAN" = "41c" ]; } && P41=1
[ "$PLAN" = "41d" ] && { P38=1; P41=1; }
# Plan 41d (status 41d, the merge guard v2) is plan 41c's design and order with the clause set v2: c2 / c8 rows carry 600 MB (plan 48's sizes) and RWM_PERF_TIMEOUT_S=200,
# c1s / c1d keep the guard size and plan 41c's timeout. The row parser (place38_parse, LD_PLAN=41d) reads the in-order delay of those rows; the scorer is score41d.
P41D=0; [ "$PLAN" = "41d" ] && P41D=1
# Plan 48 (status 48b, the bbr_rs battery) is plan 41c's design on two trees: BASE = main at launch, CAND = BASE + the section 48 commits run with
# RWM_QUIC_CC=bbr_rs, at section 48's sizes (c1s / c1d 5 GB, c2 / c8 600 MB) and with RWM_PERF_TIMEOUT_S=200. Same row parser as 41c (place38_parse, LD_PLAN=48).
P48=0; [ "$PLAN" = "48" ] && { P48=1; P38=1; P41=1; PCAND=1; }
# Plan 52 (status 52, the c8 recovery levers; REPORTED ONLY, run after the plan-41c guard in its own ledger): c8-100 at 600 MB with the arms BASE and CAND (their own binaries,
# no extra env) and three diagnostics on BASE's binary: W0 (RWM_PLACE_WDIV=0), W05 (RWM_PLACE_WDIV=0.5), WDER (RWM_PLACE_WDIV_DERIVED=1). Plan 48's instrument env and timeout.
P52=0; [ "$PLAN" = "52" ] && { P52=1; P38=1; P41=1; PCAND=1; }
# Plan 53 (status 53, stale gap reports under lever B; REPORTED ONLY, no guard): two blocks in one ledger. c8-100 at 600 MB: BASE, CAND (their own binaries, no extra env), CANDS (CAND + RWM_RECOV_SNAPVER=1),
# BASES (BASE's binary + RWM_RECOV_SNAPVER=1), CW0 (CAND's binary + RWM_PLACE_WDIV=0), n = 6 each; c1d-400 at 5 GB: BASE 12, CAND 12, CANDS 6. Plan 48's instrument env and timeout; RWM_DIAG on every row.
P53=0; [ "$PLAN" = "53" ] && { P53=1; P38=1; P41=1; PCAND=1; }
# Plan 54b (status 54, the store-budget block; REPORTED ONLY): c8-100 at 600 MB, arms B2048 / B1024 / B640 on the BASE seat (LD_BIN_BASE = cand54) and L2048 / L1024 / L640 on the CAND
# seat (LD_BIN = levb54), RWM_STORE_PATH_POOL = default / 1024 / 640, n = 6 each, rotated per group, 36 rows, RWM_DIAG=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=200 (plan 52's instrument env).
P54B=0; [ "$PLAN" = "54b" ] && { P54B=1; P38=1; P41=1; PCAND=1; }
# Plan 56 (status 56, the store-pool sweep; REPORTED ONLY, no build): ONE seat. LD_BIN (current main, pinned by LD_CAND_SHA in the envelope) runs every row; there is no BASE binary
# (P41 stays 0: no LD_BIN_BASE, no second tree, no "BASE differs from CAND" check -- the A/B does not exist here). c8-100 / c2-100 at 600 MB and c1s-400 at 5 GB, arm P<pool> =
# RWM_STORE_PATH_POOL=<pool> (nothing at the shipped 2048), P640D = pool 640 + RWM_SUCC_DUMP=1; 70 rows in blocks c8 -> c2 -> c1s -> the dump row, RWM_DIAG=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300.
P56=0; [ "$PLAN" = "56" ] && { P56=1; P38=1; PCAND=1; }
# Plans 57a / 57b (status 57a / 57b, the emission-burst block at c1s and the c1d pool sweep; REPORTED ONLY, no build): plan 56's single-seat shape (P41 stays 0: no LD_BIN_BASE, no second tree).
# 57a: c1s-400 at 5 GB, arms B64_512 / B64_448 / B256_512 = RWM_STORE_PATH_POOL and RWM_EMIT_BURST (both set on every arm), n = 21, 63 rows. 57b: c1d-400 at 5 GB, arm P<pool> =
# RWM_STORE_PATH_POOL=<pool> per path (nothing at the shipped 2048), n = 5 of six pools, 30 rows. RWM_DIAG=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300 as plan 56.
P57=0; P57A=0; P57B=0
case "$PLAN" in 57a) P57=1; P57A=1; P38=1; PCAND=1 ;; 57b) P57=1; P57B=1; P38=1; PCAND=1 ;; esac
# Plan 59 (status 59, the evicting-seat m-bar readout; REPORTED ONLY, no build): plan 56 / 57's single-seat shape (P41 stays 0). c2-100 at 600 MB, ONE arm EVICT = --protocol-hint realtime with NO
# --window-reliable (perf_rwm_c.sh RWM_C_RELIABLE=0) on the SHIPPED-DEFAULT unified machine (RWM_UNIFIED is on by default; nothing is set for it), n = 5 (seeds 42 / 7 / 42 / 7 / 42), 5 rows + a 1-row smoke. RWM_DIAG=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150 (an evicting
# seat may never complete the object: a DNF is an expected datum, as perf.rs documents for the realtime profile). RWM_GEN=0 stays (generation coding bails without retention).
P59=0; [ "$PLAN" = "59" ] && { P59=1; P38=1; PCAND=1; }
# Plans 60a / 60b (status 60, the store law's gauge session; docs/derivations/s60-registration.md): plan 56 / 59's single-seat shape (P41 stays 0). Cells c2-100, c8-100 (60a) and c1s-400 (60b) at W-pool arms
# G<W> (RWM_SLAW=1) / C<W> (RWM_SLAW=0) (no evicting row since status 60 Amendment 2). Every row's bytes, RWM_PERF_TIMEOUT_S, hint and arm env come from plan60.py armspec (the ONE table, shared with the scorer s60_score.py);
# RWM_DIAG=1 is on every row (the base env), RWM_SLAW is scrubbed first and echoed in [GATES] on both ends (plan60.row_problems), the pool knob is RWM_STORE_PATH_POOL = W / live paths.
P60=0; case "$PLAN" in 60a|60b) P60=1; P38=1; PCAND=1 ;; esac
# Plan 70a (status 70, docs/derivations/reg-c8-store-place.md): ONE seat, main's own release binary, env-only arms: c8-100 at 600 MB, P<pool> / RP<pool> (RP = + RWM_QUIC_CC=bbr_rs) = RWM_STORE_PATH_POOL=<pool>
# (nothing at 2048), 36 rows in 6 Williams-balanced groups. Every row's bytes, RWM_PERF_TIMEOUT_S=150, hint and env come from plan70.py armspec (the ONE table, shared with the scorer s70_score.py).
# A group starts only with rows x 165 s left to LD_HARD (else TRUNCATED-70a, not a failure); a VOID row is re-run ONCE at the END of the session, in its own slot.
# LD_REHEARSE=1: the 4 rehearsal rows (plan70.py plan 70r) as the smoke. RWM_PLACE_T, RWM_HOFF_GATE, RWM_BBR_PROBERTT_ROUNDS and the default-off arms of the sender / bbr_rs reviews (RWM_BBRRS_IDLE_RESTART, RWM_BBRRS_PROBERTT_NOFULL, RWM_HOFF_QWIN_AFTER, RWM_FATE_SPAN, RWM_TAPER_CADENCE) are scrubbed on every arm: [FWDENV] (perf_rwm_c.sh) is the recorded proof of what reached the endpoints.
P70=0; [ "$PLAN" = "70a" ] && { P70=1; P38=1; PCAND=1; }
# Plan 64 (status 64, F2's merge guard): its stage G IS plan 41d (LD_WITNESS64=1, below); LD_PLAN=64 reaches the battery for stage R only: c2-100 at 100 MB, Realtime at rho = 1 (RWM_C_RELIABLE is scrubbed, so perf_rwm_c.sh passes
# --window-reliable to both ends), arms RB (BASE's binary) and RC (CAND's), RWM_PERF_TIMEOUT_S=150 (the 41c instrument env: RWM_RTOBS=1 gives the [LAG] lines the lag_E readouts read), one attempt per row,
# the table and the replacement rule are plan64.py's.
# Plan 65 (status 65, the exact replication of the Realtime in-order delay lean) is plan 64's stage R with 24 pairs (48 rows), the BASE-F2-DEAD redraw (cap 4 slots) and a smoke with a conditional third row: P65 rides P64.
P64=0; P65=0; [ "$PLAN" = "65" ] && P65=1
{ [ "$PLAN" = "64" ] || [ "$PLAN" = "65" ]; } && { P64=1; P38=1; P41=1; PCAND=1; TRIES=1; }      # TRIES=1: a stage R row runs ONCE (a dead BASE warm-up or an RC row failing item 1 is the datum, never a bring-up failure to draw again; plan 63 did the same)
# Plan 67 (status 67, VM batch 1; docs/derivations/vm-batch-1-registration.md; plan67.py, s67_score.py): SEVEN binaries, not two. Every row runs the binary of its arm's SEAT (plan67.py seat), LD_BIN_<SEAT> / LD_SHA_<SEAT>
# from the envelope; the pacer seats' rows run their OWN tools tree's perf_rwm_c.sh (LD_TOOLS_<SEAT>: the tree whose lib.sh forwards RWM_PERF_RATE_MBIT, registration 1.2). Bytes, timeout, hint and env come from plan67.py
# armspec; a row runs ONCE per attempt (TRIES=1) and a precondition-witness void is re-run once by run_slot67 (plan67.py replace decides from the ledger); an S06-FAIL row never is.
[ "$P67" = 1 ] && { TRIES=1; P38=1; PCAND=1; }
# Plan 69 (status 69, reg-handoff-gate.md section 17; plan69.py, s69_score.py): stage G1 / G2 = plan 41d with LD_WITNESS69 = g1 | g2 (BASE arm = the BASE seat, CAND arm = the CAND seat: G1 with bbr_rs + the gate, G2 with no arm env = Z); stages K / A / RT / L / P
# (69bk 69ba 69brt 69bl 69bp) run the binary of each arm's SEAT (plan69.py seat: LD_BIN_<SEAT> / LD_SHA_<SEAT>), one row per attempt (TRIES=1), a precondition-witness void re-run once (plan69.py replace); bytes, timeout, hint and env from plan69.py armspec.
[ "$P69" = 1 ] && { TRIES=1; P38=1; PCAND=1; }
# Leg-rejoin guard: plan 67's shape (a row runs once; a void is re-run by run_slotrj; the row's bytes / timeout / hint / blackout / env come from plan_rejoin.py armspec, the binary from the arm's seat).
[ "$PRJ" = 1 ] && { TRIES=1; P38=1; PCAND=1; }
HINT=bulk; [ "$P59" = 1 ] && HINT=realtime; [ "$P64" = 1 ] && HINT=realtime
W69="${LD_WITNESS69:-}"; { [ -z "$W69" ] || { [ "$PLAN" = "41d" ] && { [ "$W69" = "g1" ] || [ "$W69" = "g2" ] || [ "$W69" = "g3" ]; }; }; } || { echo "ABORT-PLAN LD_WITNESS69=$W69 is defined for the plan-41d stage only (g1|g2|g3), not $PLAN"; exit 3; }
[ "$W69" = "g3" ] && P69C=1      # plan 69c's stage G3 (plan 41d, the CAND arm = R4) is a 69c row source too: the session's extra scrub below
W67="${LD_WITNESS67:-}"; { [ -z "$W67" ] || { [ "$PLAN" = "41d" ] && { [ "$W67" = "g1" ] || [ "$W67" = "g2" ]; }; }; } || { echo "ABORT-PLAN LD_WITNESS67=$W67 is defined for the plan-41d stage only (g1|g2), not $PLAN"; exit 3; }
# Plan 64's stage G = plan 41d + the F2 row witnesses (LD_WITNESS64=1; run_all carries it for LD_PLAN=64): the parser reads it.
W64="${LD_WITNESS64:-0}"; [ "$W64" = 1 ] && [ "$PLAN" != "41d" ] && { echo "ABORT-PLAN LD_WITNESS64=1 is defined for the plan-41d stage only, not $PLAN"; exit 3; }
# Plans 61a / 61b (status 61, docs/derivations/s61-registration.md): plan 60's single-seat shape at c3-25 (61a) and c2-100 (61b), arms G<W> only (RWM_SLAW=1, Bulk). Every row's bytes, RWM_PERF_TIMEOUT_S, hint and arm env come from
# plan61.py armspec (the ONE table, shared with the scorer s61_score.py); the arms of 61a derive from LD_KNEE61 (the rehearsal's PILOT61 W-hat; none: ABORT-PILOT); LD_CTL61=512 selects the control fallback.
{ [ "$P61" = 1 ] || [ "$P62" = 1 ]; } && { P38=1; PCAND=1; }
# Plan 51 (status 51, block 51: the off-Bulk baseline and the delta sweep; docs/derivations/s51-design.md, tables in plan51.py, readouts in s51_score.py): main's binary at launch, ONE seat (P41 stays 0), one cell per
# launch (LD_CELL = c2-100 | c8-100), 600 MB, RWM_PERF_TIMEOUT_S=200. Every row's hint, bytes, timeout and RWM_DELTA come from plan51.py armspec. Plan 51e (block E: the evicting seat with the spare-clamp gauge, paced; plan51e.py /
# s51e_score.py): the s51e-tree binary, c2-100, Realtime hint, RWM_C_RELIABLE=0 RWM_SLAW=1 and RWM_PERF_RATE_MBIT on the paced arms (from plan51e.py armspec). Both scrub RWM_DELTA, RWM_COPA_DELTA, RWM_COPA_WIRE,
# RWM_COMPLETION_EXPOSURE, RWM_MIN_R, RWM_CC_PACE and RWM_PERF_RATE_MBIT before the arm env (SCRUB_EXTRA; no other plan's scrub list changes).
P51=0; [ "$PLAN" = "51" ] && { P51=1; P38=1; PCAND=1; }
P51E=0; [ "$PLAN" = "51e" ] && { P51E=1; P38=1; PCAND=1; }
# Plan 63 (status 63, F2's first VM contact; plan63.py): TWO seats on c2-100 at the Realtime hint with plan 51e's own arms. Arm C<x> = CONTROL = the BASE binary (LD_BIN_BASE, pinned LD_SHA_BASE), arm F<x> = CAND = the
# main binary (LD_BIN / LD_SHA). CONTROL is expected to fail the warm-up, so a row runs ONCE (LD_BRINGUP_TRIES forced to 1: a failed warm-up is the datum, not a bring-up failure) and nothing is replaced.
P63=0; [ "$PLAN" = "63" ] && { P63=1; P38=1; PCAND=1; TRIES=1; }
# Plan 68 (status 68, the hand-off gate's step 1; plan68.py / s68_report.py, reported only) is plan 63's two-seat shape: arms B* run the BASE seat (LD_BIN_BASE, pinned LD_SHA_BASE), R* and G* the CAND seat (LD_BIN, LD_SHA:
# R4 and GATE are ONE binary, the gate's arm is RWM_HOFF_GATE=1). The bring-up retry stays at its default: no row here is expected to fail its warm-up.
P68=0; P68R=0; P68S=0; P68T=0; P68U=0; P68V=0; { [ "$PLAN" = "68" ] || [ "$PLAN" = "68r" ] || [ "$PLAN" = "68s" ] || [ "$PLAN" = "68t" ] || [ "$PLAN" = "68u" ] || [ "$PLAN" = "68v" ]; } && { P68=1; P63=1; P38=1; PCAND=1; }; [ "$PLAN" = "68r" ] && P68R=1; [ "$PLAN" = "68s" ] && P68S=1; [ "$PLAN" = "68t" ] && P68T=1; [ "$PLAN" = "68u" ] && P68U=1; [ "$PLAN" = "68v" ] && P68V=1      # 68r = plan68.py's rerun table (36 rows); 68s = its second rerun (30 rows)
SCRUB_DEFAULT_OFF=()
SCRUB_EXTRA=()
# default-off arms and test knobs (scrub_env.txt: `name <VAR>` / `prefix <PREFIX>`): every matching variable in the environment is unset for every row of every plan, before the arm env
if [ -f "$HERE/scrub_env.txt" ]; then
  while read -r _sk _sv; do
    case "$_sk" in
      name) SCRUB_DEFAULT_OFF+=(-u "$_sv") ;;
      prefix) for _ev in $(compgen -e); do case "$_ev" in "$_sv"*) SCRUB_DEFAULT_OFF+=(-u "$_ev") ;; esac; done ;;
    esac
  done < "$HERE/scrub_env.txt"
else
  _lb_say "ABORT-SCRUB scrub_env.txt is missing"; exit 3
fi
{ [ "$P51" = 1 ] || [ "$P51E" = 1 ] || [ "$P63" = 1 ] || [ "$P67" = 1 ]; } && SCRUB_EXTRA=(-u RWM_DELTA -u RWM_COPA_DELTA -u RWM_COPA_WIRE -u RWM_COMPLETION_EXPOSURE -u RWM_MIN_R -u RWM_CC_PACE -u RWM_PERF_RATE_MBIT)
[ "$SK" = 1 ] && SCRUB_EXTRA+=(-u RWM_HOFF_TIMER_WANTED -u RWM_HOFF_TIMER_FOLLOW -u RWM_PERF_RATE_MBIT -u RWM_PERF_BURST -u RWM_DELTA)      # the stack guard: F1's timer switch is set by the F1 arm env only (after the scrub), RWM_DELTA on M only, the pacer on P and L only
[ "$OB" = 1 ] && SCRUB_EXTRA+=(-u RWM_DELTA)      # the off-Bulk guard: RWM_DELTA is set on M and C only (the arm env, after the scrub)
{ [ "$P69" = 1 ] || [ -n "$W69" ]; } && SCRUB_EXTRA+=(-u RWM_PERF_RATE_MBIT -u RWM_PERF_BURST)      # plan 69: no row inherits a pacing source (K, A, RT and the guard stages are unpaced; L and P set the rate through their arm env)
# plan 69c (reg-bbrrs-alone.md section 2): no launch env can set the gate, a pacer or a controller knob on any arm: the session scrubs the plan-51 / 63 / 67 knobs too, which only those plans carried
[ "$P69C" = 1 ] && SCRUB_EXTRA+=(-u RWM_CC_PACE -u RWM_DELTA -u RWM_MIN_R -u RWM_COPA_DELTA -u RWM_COPA_WIRE -u RWM_COMPLETION_EXPOSURE -u RWM_CC_PACE_HR -u RWM_COPA_FEED -u RWM_COPA_COMPETE -u RWM_INFL_CAP -u RWM_INFL_BDP -u RWM_REACT_CAP)
[ "$P68" = 1 ] && SCRUB_EXTRA+=(-u RWM_PERF_BURST)      # plan 68: no row inherits a burst source (the BU arms set it) (RWM_QUIC_CC and RWM_HOFF_GATE are scrubbed for every plan below, so R4 leaves the gate unset whatever the shell holds)
# Leg-rejoin guard: plan 67's scrub plus RWM_BLACKOUT (the row's own, blk_env in run_one, is the only one that reaches perf_rwm_c.sh). Its own line: the plan 51 / 63 / 67 line above is string-pinned.
[ "$PRJ" = 1 ] && SCRUB_EXTRA+=(-u RWM_DELTA -u RWM_COPA_DELTA -u RWM_COPA_WIRE -u RWM_COMPLETION_EXPOSURE -u RWM_MIN_R -u RWM_CC_PACE -u RWM_PERF_RATE_MBIT -u RWM_BLACKOUT -u RWM_RATE_TSEND)
[ "$PRJ" = 1 ] && SCRUB_EXTRA+=(-u LD_NEIGH_PIN)      # the rejoin-5 neighbour pin reaches a row only through blk_env (run_one)
# Plan 54 (the guard) is plan 41d unchanged; LD_WITNESS54=1 (run_all carries it for LD_PLAN=54) adds the row witnesses in the parser and the [SNAPV] preflight below.
W54="${LD_WITNESS54:-0}"; [ "$W54" = 1 ] && [ "$PLAN" != "41d" ] && { echo "ABORT-PLAN LD_WITNESS54=1 is defined for the plan-41d stage only, not $PLAN"; exit 3; }
BIN_BASE=""; WANT_BASE=""
if [ "$P41" = 1 ] || [ "$P46" = 1 ] || [ "$P63" = 1 ]; then
  BIN_BASE="${LD_BIN_BASE:?LD_BIN_BASE}"
  WANT_BASE="${LD_SHA_BASE:?LD_SHA_BASE}"
fi
# Plan 34 reads the receiver task's [RDIAG] line (R3); the other plans keep it unset.
RDIAG_ENV=()
[ "$PLAN" = "34" ] && RDIAG_ENV=(RWM_RDIAG=1)
# The per-plan instrument env and the driver-output lines the ledger keeps.
INSTR_ENV=(RWM_ACKDIAG=1 RWM_LOOPDIAG=1 RWM_PERF_TIMEOUT_S=150)
KEEP_PAT='summary|"dnf"|CPU:|GUARD|\[TRUTH\]|--- RWM-C perf|--- F2'
if [ "$PLAN" = "36" ] || [ "$PLAN" = "40" ]; then
  INSTR_ENV=(RWM_PERF_TIMEOUT_S=300)
  KEEP_PAT="$KEEP_PAT|\[CAPTURE|\[SNAP\]|QDISC cli"
fi
if [ "$P38" = 1 ] || [ "$P46" = 1 ]; then
  INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150)
fi
if [ "$P43" = 1 ]; then
  INSTR_ENV=(RWM_ORACLE_DIAG=1 RWM_PERF_TIMEOUT_S=200)
fi
{ [ "$P48" = 1 ] || [ "$P52" = 1 ] || [ "$P53" = 1 ] || [ "$P54B" = 1 ]; } && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=200)
# Plan 54b only: 300 s. Under H-hold B640's floor of 20 Mbit/s needs 240 s for 600 MB (status 54 amendment); plan 54 / 41d keep 200.
[ "$P54B" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300)
# Plan 56: 300 s as plan 54b (the small-pool c8 rows run at the H-hold floor). RWM_RTOBS=1 is kept from plan 54b's instrument env so the c8 control stays comparable with the section-54b B640 rows it is re-based on.
[ "$P56" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300)
# Plans 57a / 57b: plan 56's instrument env (RWM_RTOBS kept: both blocks are compared with section 56's rows).
[ "$P57" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=300)
# Plan 59: RWM_DIAG=1 (every row) RWM_RDIAG=1 as the status asks; no RWM_RTOBS (not asked for, and it is an extra gauge); 150 s (a DNF is expected, the LATE window needs 5 s + a few ticks).
[ "$P59" = 1 ] && INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150)
# Plans 60a / 60b: RWM_RDIAG=1 on every row (as section 56 and plan 59); RWM_RTOBS=1 comes through the arm env of every G / C row (plan60.arm_env: section 56's instrument env, the registration is silent; plan 59's EVICT rows
# carry none). The registered G/C pairs still differ in RWM_SLAW alone. The per-row timeout is the arm's (tmo_env).
[ "$P60" = 1 ] && INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150)
[ "$P70" = 1 ] && { INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=150); KEEP_PAT="$KEEP_PAT|\[FWDENV\]"; }      # plan 70: plan 56's instrument env; the per-row timeout is the arm's (tmo_env)
[ "$P61" = 1 ] && INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=120)      # plan 61: as plan 60; the per-row timeout is the arm's (tmo_env)
# Plan 62: plan 61's instrument env plus the live-netem witness (perf_rwm_c.sh prints `[NETEM] tag=pre|post` for both legs; the row's check below stops the launch on a jitter term: ABORT-NETEM).
if [ "$P62" = 1 ]; then INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=120 RWM_NETEM_WITNESS=1); KEEP_PAT="$KEEP_PAT|\[NETEM\]"; fi
# Plan 67: the guard's instrument env (RWM_RTOBS gives the [LAG] lines, RWM_RDIAG the receiver's below_floor); the per-row timeout is the arm's (tmo_env). The twins' [ACCT] / [ACCT-RX] lines are kept in the ledger by run_one (ACCT-KEPT).
[ "$P67" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=200)
[ "$P69" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=200)      # plan 69: plan 41d's instrument env on every row (section 17.1); the per-row timeout is the arm's (tmo_env)
[ "$PRJ" = 1 ] && INSTR_ENV=(RWM_PERF_TIMEOUT_S=200)      # the [DIAG] / [RJ] lines need nothing beyond RWM_DIAG=1 (every row); the blackout is the row's RWM_BLACKOUT (run_one)
# Plan 51e: plan 59's env (RWM_DIAG=1 RWM_RDIAG=1, no RWM_RTOBS); the per-row timeout is the arm's (75 s paced, 30 s U). Plan 51: plan 48-54's guard env (RWM_RTOBS=1 RWM_RDIAG=1) at 200 s.
[ "$P51E" = 1 ] && INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=75)
[ "$P63" = 1 ] && INSTR_ENV=(RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=75)      # plan 63: plan 51e's instrument env; the per-row timeout is the arm's (tmo_env)
[ "$P68" = 1 ] && INSTR_ENV=(RWM_PERF_TIMEOUT_S=200)      # plan 68: RWM_DIAG=1 (every row, from the arm env and below) is the only gauge env; the per-row timeout is the arm's (tmo_env)
[ "$P51" = 1 ] && INSTR_ENV=(RWM_RTOBS=1 RWM_RDIAG=1 RWM_PERF_TIMEOUT_S=200)
# Plan 48's per-cell sizes (status 48b / 48 Step 1); the cell names keep their scenario. bbr48_score / place38_parse.BYTES48 is the scorer's copy.
p48_bytes() { case "$1" in c1s-400|c1d-400) echo 5000000000 ;; c2-100|c8-100) echo 600000000 ;; *) echo "" ;; esac; }
# Plan 41d's long cells (place38_parse.BYTES41D / TIMEOUT41D are the scorer's copy; test_guard_v2.py asserts they agree). Empty = the cell keeps the guard size.
p41d_bytes() { case "$1" in c2-100|c8-100) echo 600000000 ;; *) echo "" ;; esac; }
p41d_timeout() { case "$1" in c2-100|c8-100) echo 200 ;; *) echo "" ;; esac; }
# Plan 52's only cell (place38_parse.BYTES52 / REPORT_CELL52 are the scorer's copy; test_tail52.py asserts they agree).
p52_bytes() { case "$1" in c8-100) echo 600000000 ;; *) echo "" ;; esac; }
# Plan 53's two cells (place38_parse.BYTES53 is the scorer's copy; test_snap53.py asserts they agree): c8-100 as plan 52, c1d-400 at section 48's 5 GB.
p53_bytes() { case "$1" in c8-100) echo 600000000 ;; c1d-400) p48_bytes "$1" ;; *) echo "" ;; esac; }
# Plan 54b's only cell (place38_parse.CELL54B / BYTES52 are the scorer's copy; test_pool54.py asserts it).
p54b_bytes() { case "$1" in c8-100) echo 600000000 ;; *) echo "" ;; esac; }
# Plan 56's three cells (place38_parse.BYTES56 is the scorer's copy; test_pool56.py asserts it).
p56_bytes() { case "$1" in c8-100|c2-100) echo 600000000 ;; c1s-400) echo 5000000000 ;; *) echo "" ;; esac; }
# Plans 57a / 57b: c1s-400 (57a) and c1d-400 (57b), both 5 GB (place38_parse.BYTES57 is the scorer's copy; test_pool57.py asserts it).
p57_bytes() { case "$1" in c1s-400|c1d-400) echo 5000000000 ;; *) echo "" ;; esac; }
# Plan 59's only cell (place38_parse.BYTES59 is the scorer's copy; test_mbar59.py asserts it).
p59_bytes() { case "$1" in c2-100) echo 600000000 ;; *) echo "" ;; esac; }
# Plan 43's per-cell constants (status section 43; place43_parse.CELLS is the scorer's copy, test_place43_parse.py asserts they agree).
p43_bytes() { case "$1" in c2-100) echo 600000000 ;; c1s-400) echo 5000000000 ;; *) echo "" ;; esac; }
p43_l()     { case "$1" in c2-100) echo 9773 ;; c1s-400) echo 97733 ;; *) echo "" ;; esac; }
p43_h()     { case "$1" in c2-100) echo 1536 ;; c1s-400) echo 2048 ;; *) echo "" ;; esac; }
OUT="$OUTDIR/${TAG}.log"
DDIR="$OUTDIR/diag-${TAG}"
mkdir -p "$OUTDIR" "$DDIR"
: > "$OUT" 2>/dev/null || { echo "ABORT-SENTINEL-UNWRITABLE $OUT"; exit 3; }
LB_TAG=loopdiag_battery
LB_LOG="$OUT"

# The instruments and gates the arms need must be in the binary.
# Plan 36 runs main's binary, which lacks both instruments: it asks only for the store override it sets.
if [ "$P43" = 1 ]; then preflight_binary "$BIN" "RWM_STORE_LAW" "oracle store law ACTIVE" "RWM_ORACLE_L_DGPS" "RWM_ORACLE_HOLD" "RWM_ORACLE_DIAG" "RWM_ORACLE_GAIN" "RWM_ORACLE_BRAKE_OFFSET_US"
elif [ "$PCAND" = 1 ]; then
  # CAND must contain the promotion (no RWM_PLACE_WIRE token) and BASE is main's: neither may carry the arm.
  preflight_binary "$BIN" "RWM_STORE"
  # Plan 56: the one binary must carry the pool knob and the raw successor dump it varies and reads.
  if [ "$P56" = 1 ]; then preflight_binary "$BIN" "RWM_STORE_PATH_POOL" "RWM_SUCC_DUMP"; fi
  # Plans 57a / 57b: the one binary must carry the pool knob and the emission-burst knob whose [GATES] echo the rows are checked against.
  if [ "$P57" = 1 ]; then preflight_binary "$BIN" "RWM_STORE_PATH_POOL" "RWM_EMIT_BURST"; fi
  # Plan 59: the one binary must carry the unified shed gate and its liveness echo.
  if [ "$P59" = 1 ]; then preflight_binary "$BIN" "RWM_UNIFIED_SHED" "unified overload shedding ACTIVE"; fi
  # Plans 60a / 60b: the gauge binary: the RWM_SLAW gate, the [SLAW] window line, the pool knob, and the evicting seat's shed gate (the EVICT rows).
  # -F for the window line: "[SLAW] t=" is a bracket expression to grep otherwise (as plan 48's [QCC] check).
  if [ "$P60" = 1 ] || [ "$P61" = 1 ] || [ "$P62" = 1 ]; then
    preflight_binary "$BIN" "RWM_SLAW" "RWM_STORE_PATH_POOL" "RWM_UNIFIED_SHED" "unified overload shedding ACTIVE"
    [ "$P62" = 1 ] && preflight_binary "$BIN" "RWM_RTT_DUMP"
    grep -aqF -- "[SLAW] t=" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA binary $BIN has no [SLAW] window line: it is not the gauge build"; exit 5; }
  fi
  # Plan 70: main's binary: the pool knob, the controller switch with both echoes, the cap-clamp gauge and the [QCC] block with its qal= witness. -F for every token: "[SUMCAP]" is a bracket expression otherwise.
  if [ "$P70" = 1 ]; then
    preflight_binary "$BIN" "RWM_STORE_PATH_POOL" "RWM_QUIC_CC"
    for _tok in "RWM_STORE_PATH_POOL" "RWM_QUIC_CC" "burst-robust BBR" "quinn congestion controller: BBR" "[SUMCAP]" "[QCC] t=" "qal="; do
      grep -aqF -- "$_tok" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA binary $BIN has no '$_tok': it is not the plan-70 build"; exit 5; }
    done
  fi
  # Plan 51e: the evicting seat's shed gate, the gauge ([SLAW] window line and the spc= field of [WSTORE]) and the pacing knob with its liveness echo. Plan 51: the delta override and the emission-batching echo.
  if { [ "$P51E" = 1 ] || [ "$P63" = 1 ]; } && [ "$P68" != 1 ]; then
    preflight_binary "$BIN" "RWM_SLAW" "RWM_UNIFIED_SHED" "unified overload shedding ACTIVE" "RWM_PERF_RATE_MBIT"
    grep -aqF -- "[SLAW] t=" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA binary $BIN has no [SLAW] window line: it is not the gauge build"; exit 5; }
    grep -aqF -- "spc=" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA binary $BIN has no spc= field (the spare-clamp gauge): it is not s51e-tree"; exit 5; }
    grep -aqF -- "offered-load pacing ACTIVE" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA binary $BIN has no offered-load pacing echo: it is not s51e-tree"; exit 5; }
  fi
  if [ "$P51" = 1 ]; then preflight_binary "$BIN" "RWM_DELTA" "emission batching ACTIVE" "emission batching out of scope"; fi
  if grep -aq -- "RWM_PLACE_WIRE" "$BIN" 2>/dev/null; then _lb_say "ABORT-CAND the CAND binary $BIN still carries RWM_PLACE_WIRE: it does not contain the promotion"; exit 5; fi
elif [ "$P38" = 1 ]; then preflight_binary "$BIN" "RWM_STORE" "RWM_PLACE_WIRE"
elif [ "$PLAN" = "36" ] || [ "$PLAN" = "40" ]; then preflight_binary "$BIN" "RWM_STORE"
else preflight_binary "$BIN" "ACKDIAG" "LOOPDIAG"; fi
[ "$PLAN" = "27" ] && preflight_binary "$BIN" "burst-robust BBR"
if [ "$P48" = 1 ]; then
  # CAND carries the [QCC] gauge and the RWM_QUIC_CC override; BASE (main) has no [QCC] line. -F: "[QCC]" is a bracket expression otherwise.
  grep -aqF -- "[QCC] t=" "$BIN" 2>/dev/null || { _lb_say "ABORT-CAND the CAND binary $BIN has no [QCC] gauge: it does not contain the section 48 commits"; exit 5; }
  grep -aqF -- "RWM_QUIC_CC" "$BIN" 2>/dev/null || { _lb_say "ABORT-CAND the CAND binary $BIN has no RWM_QUIC_CC"; exit 5; }
fi
[ "$PLAN" = "29" ] && preflight_binary "$BIN" "power store law ACTIVE"
GOT="$(sha256sum "$BIN" | cut -d' ' -f1)"
[ "$GOT" = "$WANT" ] || { _lb_say "ABORT-SHA start: $GOT != $WANT"; exit 5; }
[ "$PLAN" != "43b" ] || [ "$GOT" = "$SHA43" ] || { _lb_say "ABORT-SHA plan 43b needs the binary of status 43 ($SHA43), got $GOT"; exit 5; }
if [ "$P67" = 1 ]; then
  # Plan 67: every seat this stage runs, before any row: the file, its sha against the pin the envelope checked, and the strings that identify it (plan67.py strings: ABORT-SEAT on a mix-up of two trees).
  for _seat in ${LD_SEATS67:?LD_SEATS67 (the seats this stage runs)}; do
    _bv="LD_BIN_$_seat"; _sv="LD_SHA_$_seat"; _tv="LD_TOOLS_$_seat"
    [ -n "${!_bv:-}" ] && [ -n "${!_sv:-}" ] || { _lb_say "ABORT-SHA plan 67 seat $_seat: $_bv / $_sv unset"; exit 5; }
    preflight_binary "${!_bv}" "RWM_STORE"
    [ "$(sha256sum "${!_bv}" | cut -d' ' -f1)" = "${!_sv}" ] || { _lb_say "ABORT-SHA plan 67 seat $_seat: ${!_bv} does not hash to its pin ${!_sv}"; exit 5; }
    while read -r _kind _str; do
      case "$_kind" in
        need) grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan 67 seat $_seat: the binary has no '$_str' string"; exit 5; } ;;
        forbid) ! grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan 67 seat $_seat: the binary carries '$_str'"; exit 5; } ;;
      esac
    done < <(python3 ./plan67.py strings "$_seat")
    { [ -z "${!_tv:-}" ] || [ -f "${!_tv}/perf_rwm_c.sh" ]; } || { _lb_say "ABORT-BIN plan 67 seat $_seat: no perf_rwm_c.sh in ${!_tv}"; exit 5; }
  done
fi
if [ "$P69" = 1 ] || [ -n "$W69" ]; then
  # Plan 69: every seat this stage runs, before any row: the file, its sha against the pin the envelope checked, and the strings that identify it (plan69.py strings: ABORT-SEAT on a mix-up of two trees).
  for _seat in ${LD_SEATS69:?LD_SEATS69 (the seats this stage runs)}; do
    _bv="LD_BIN_$_seat"; _sv="LD_SHA_$_seat"
    [ -n "${!_bv:-}" ] && [ -n "${!_sv:-}" ] || { _lb_say "ABORT-SHA plan 69 seat $_seat: $_bv / $_sv unset"; exit 5; }
    preflight_binary "${!_bv}" "RWM_STORE"
    [ "$(sha256sum "${!_bv}" | cut -d' ' -f1)" = "${!_sv}" ] || { _lb_say "ABORT-SHA plan 69 seat $_seat: ${!_bv} does not hash to its pin ${!_sv}"; exit 5; }
    while read -r _kind _str; do
      case "$_kind" in
        need) grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan 69 seat $_seat: the binary has no '$_str' string"; exit 5; } ;;
        forbid) ! grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan 69 seat $_seat: the binary carries '$_str'"; exit 5; } ;;
      esac
    done < <(python3 "$P69STR" strings "$_seat")      # the off-Bulk guard (LD_OB_REG set): plan_offbulk.py strings (RWM_STORE and the registered law gauge token), also on its plan-41d stage G
  done
fi
if [ "$PRJ" = 1 ]; then
  # Leg-rejoin guard: every seat this stage runs (LD_SEATSRJ = B M S), before any row: the file, its sha against the pin the envelope checked, and the strings that identify it (plan_rejoin.py strings:
  # M and S carry the `[RJ]` readout, B must not; only S carries the T-send gauge).
  for _seat in ${LD_SEATSRJ:?LD_SEATSRJ (the seats this stage runs)}; do
    _bv="LD_BIN_$_seat"; _sv="LD_SHA_$_seat"
    [ -n "${!_bv:-}" ] && [ -n "${!_sv:-}" ] || { _lb_say "ABORT-SHA plan $PLAN seat $_seat: $_bv / $_sv unset"; exit 5; }
    preflight_binary "${!_bv}" "RWM_STORE"
    [ "$(sha256sum "${!_bv}" | cut -d' ' -f1)" = "${!_sv}" ] || { _lb_say "ABORT-SHA plan $PLAN seat $_seat: ${!_bv} does not hash to its pin ${!_sv}"; exit 5; }
    while read -r _kind _str; do
      case "$_kind" in
        need) grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan $PLAN seat $_seat: the binary has no '$_str' string"; exit 5; } ;;
        forbid) ! grep -aqF -- "$_str" "${!_bv}" 2>/dev/null || { _lb_say "ABORT-SEAT plan $PLAN seat $_seat: the binary carries '$_str'"; exit 5; } ;;
      esac
    done < <(python3 "$RJPY" strings "$_seat")
  done
fi
if [ "$P68" = 1 ]; then
  # Plan 68: the CAND seat (R4 + GATE, one binary) carries the gate's arm, the [HOFF] gauge and the bbr_rs override; the BASE seat carries the gauge too (main plus the gauge commit); two different files, two different shas,
  # each equal to its pin. A paced cell (LR and PC, built since the pacer is restored) needs the pacing echo in BOTH binaries: a binary without it would run the row silently unpaced; a plan with a BU row (68s) needs the RWM_PERF_BURST knob in both too.
  preflight_binary "$BIN" "RWM_HOFF_GATE" "RWM_QUIC_CC"
  preflight_binary "$BIN_BASE" "RWM_STORE"
  if [ "$P68U" = 1 ] || [ "$P68V" = 1 ]; then preflight_binary "$BIN_BASE" "RWM_HOFF_GATE" "RWM_QUIC_CC"; fi      # 68u / 68v: the BASE seat runs bbr_rs and GATE arms too
  for _b68 in "$BIN" "$BIN_BASE"; do
    grep -aqF -- "[HOFF] t=" "$_b68" 2>/dev/null || { _lb_say "ABORT-SEAT plan 68: binary $_b68 has no [HOFF] gauge (every arm carries it: BASE is main plus the gauge commit)"; exit 5; }
    [ "$(python3 ./plan68.py needs-pacer)" != 1 ] || grep -aqF -- "offered-load pacing ACTIVE" "$_b68" 2>/dev/null || { _lb_say "ABORT-PACER plan 68: binary $_b68 has no offered-load pacing echo (a paced cell would run unpaced)"; exit 5; }
    [ "$(python3 ./plan68.py needs-burst "$PLAN")" != 1 ] || grep -aqF -- "RWM_PERF_BURST" "$_b68" 2>/dev/null || { _lb_say "ABORT-PACER plan $PLAN: binary $_b68 has no RWM_PERF_BURST knob (the bursty cell would run unpaced)"; exit 5; }
  done
  [ "$BIN_BASE" != "$BIN" ] || { _lb_say "ABORT-SHA BASE and CAND are the same path"; exit 5; }
  GOTB="$(sha256sum "$BIN_BASE" | cut -d' ' -f1)"
  [ "$GOTB" = "$WANT_BASE" ] || { _lb_say "ABORT-SHA start (BASE): $GOTB != $WANT_BASE"; exit 5; }
  [ "$GOTB" != "$WANT" ] || { _lb_say "ABORT-SHA BASE and CAND binaries are identical"; exit 5; }
elif [ "$P63" = 1 ]; then
  # Plan 63: the CONTROL seat (BASE) must run, carry the same E-block tokens as the CAND (the e-tree binary has the gauge, the shed gate and the pacer), be a different file with a different sha, and equal its pin.
  preflight_binary "$BIN_BASE" "RWM_SLAW" "RWM_UNIFIED_SHED" "unified overload shedding ACTIVE" "RWM_PERF_RATE_MBIT"
  [ "$BIN_BASE" != "$BIN" ] || { _lb_say "ABORT-SHA CONTROL and CAND are the same path"; exit 5; }
  GOTB="$(sha256sum "$BIN_BASE" | cut -d' ' -f1)"
  [ "$GOTB" = "$WANT_BASE" ] || { _lb_say "ABORT-SHA start (CONTROL): $GOTB != $WANT_BASE"; exit 5; }
  [ "$GOTB" != "$WANT" ] || { _lb_say "ABORT-SHA CONTROL and CAND binaries are identical"; exit 5; }
fi
if [ "$P41" = 1 ] || [ "$P46" = 1 ]; then
  # BASE is main's binary: it must run, carry RWM_STORE, and must NOT carry the arm (a mix-up of the two trees reads here).
  preflight_binary "$BIN_BASE" "RWM_STORE"
  if grep -aq -- "RWM_PLACE_WIRE" "$BIN_BASE" 2>/dev/null; then _lb_say "ABORT-SHA BASE binary $BIN_BASE carries RWM_PLACE_WIRE: it is not main's"; exit 5; fi
  [ "$BIN_BASE" != "$BIN" ] || { _lb_say "ABORT-SHA BASE and MAIN are the same path"; exit 5; }
  # Plan 52: the diagnostic arms run BASE's binary, so it must carry the RWM_PLACE_WDIV echo. -F with the `=`: the bare name is a prefix of RWM_PLACE_WDIV_DERIVED, which main has.
  if { [ "$P52" = 1 ] || [ "$P53" = 1 ]; } && ! grep -aqF -- " RWM_PLACE_WDIV=" "$BIN_BASE" 2>/dev/null; then _lb_say "ABORT-SHA BASE binary $BIN_BASE has no RWM_PLACE_WDIV echo: it does not contain the diagnostic (main must hold it at launch)"; exit 5; fi
  # Plan 53: both binaries carry the RWM_RECOV_SNAPVER echo (BASES runs BASE's, CANDS CAND's) and CAND the RWM_PLACE_WDIV echo (CW0 runs on it).
  if [ "$P53" = 1 ]; then
    for b in "$BIN_BASE" "$BIN"; do
      grep -aqF -- "RWM_RECOV_SNAPVER" "$b" 2>/dev/null || { _lb_say "ABORT-SHA binary $b has no RWM_RECOV_SNAPVER echo: it does not contain the dup-diag arm"; exit 5; }
    done
    grep -aqF -- " RWM_PLACE_WDIV=" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA CAND binary $BIN has no RWM_PLACE_WDIV echo (CW0 runs on it)"; exit 5; }
  fi
  # Plan 54 (guard): CAND carries the [SNAPV] gauge, BASE (main) does not. Plan 54b: both builds carry it (cand54 and levb54). -F: "[SNAPV]" is a bracket expression otherwise.
  if [ "$W54" = 1 ]; then
    grep -aqF -- "[SNAPV] site=" "$BIN" 2>/dev/null || { _lb_say "ABORT-SHA CAND binary $BIN has no [SNAPV] gauge: it does not contain the snapshot-order law"; exit 5; }
    if grep -aqF -- "[SNAPV] site=" "$BIN_BASE" 2>/dev/null; then _lb_say "ABORT-SHA BASE binary $BIN_BASE carries the [SNAPV] gauge: it is not main's"; exit 5; fi
  fi
  if [ "$P54B" = 1 ]; then
    for b in "$BIN_BASE" "$BIN"; do
      grep -aqF -- "[SNAPV] site=" "$b" 2>/dev/null || { _lb_say "ABORT-SHA binary $b has no [SNAPV] gauge: it does not contain the snapshot-order law"; exit 5; }
      grep -aqF -- "RWM_STORE_PATH_POOL" "$b" 2>/dev/null || { _lb_say "ABORT-SHA binary $b has no RWM_STORE_PATH_POOL knob"; exit 5; }
    done
  fi
  if [ "$P48" = 1 ] && grep -aqF -- "[QCC] t=" "$BIN_BASE" 2>/dev/null; then _lb_say "ABORT-SHA BASE binary $BIN_BASE carries the [QCC] gauge: it is not main's"; exit 5; fi
  GOTB="$(sha256sum "$BIN_BASE" | cut -d' ' -f1)"
  [ "$GOTB" = "$WANT_BASE" ] || { _lb_say "ABORT-SHA start (BASE): $GOTB != $WANT_BASE"; exit 5; }
  [ "$GOTB" != "$WANT" ] || { _lb_say "ABORT-SHA BASE and MAIN binaries are identical"; exit 5; }
fi
# /proc/stat procs_running, a per-row covariate (status section 41).
procs_running() { awk '/^procs_running/{print $2}' "$PROCFS"/stat 2>/dev/null || echo -1; }
if pgrep -x raptorpath >/dev/null 2>&1; then
  _lb_say "BUSY: raptorpath already running -- aborting"; exit 3
fi

cell_spec() { # cell -> "scenA scenB mode bytes"
  case "$1" in
    c1s-400) echo "c1 c1 single 400000000" ;;
    c2-100)  echo "c2 c2 single 100000000" ;;
    f200|f400) echo "c2 c2 single 100000000" ;;      # batch 2 stage TF: c2-100 with a burst source (the row's bytes and RWM_PERF_BURST come from plan_offbulk.py armspec)
    c3j0-25) echo "c3j0 c3j0 single 25000000" ;;   # status 62: c3's line with the jitter removed (lib.sh scenario c3j0); every row's bytes come from plan62.py
    c3-25)   echo "c3 c3 single 25000000" ;;      # status 61: 20 Mbit/s, 20 ms one way, 5 ms jitter, GE 2 % / 40 % (stage3_parse.CELL_SPEC has it); every row's bytes come from plan61.py
    c1d-400) echo "c1 c1 dual 400000000" ;;
    c8-100)  echo "c2 c3 dual 100000000" ;;
    c8-500)  echo "c2 c3 dual 500000000" ;;
    c1d-3500) echo "c1 c1 dual 3500000000" ;;
    c2slot-100) echo "c2slot c2slot single 100000000" ;;
    c2tbf-100)  echo "c2tbf c2tbf single 100000000" ;;
    *) echo "" ;;
  esac
}

# /proc/pressure/io `full avg10`: a per-row covariate (flagged in the parser, never a void).
io_full10() { awk '/^full/{for(i=1;i<=NF;i++) if($i ~ /^avg10=/){sub("avg10=","",$i); print $i}}' "$PROCFS"/pressure/io 2>/dev/null || echo -1; }

ATTEMPT_OFF=0      # added to the attempt number in a row's per-row log names (plan 56's replacement run; 0 everywhere else)
run_one() { # cell arm seed rep [knee|store] [variant]   (arm: MAIN|S<n>|DEF<n>|BRS<n>|PWR|KNEE|WIRE; knee = the cell's knee n, KNEE only; plan 38: the 5th is the store, def|<n>)
  local cell="$1" arm="$2" seed="$3" rep="$4" knee="${5:-}" ca cb mode bytes t0 rc wall attempt sha
  local cot_b=0 cot_a=0 cot=0 RBIN="$BIN" RWANT="$WANT" procs_b=-1 procs_a=-1 rowslot=""
  # plan 69c: G3's reported Z rows run INSIDE G3's battery run (interleaved, section 3) as rows of plan 69cz: the whole row (spec, seat, parser, P69ROW) is read as a 69b-style row, in the same ledger file beside the P38ROW pools
  if [ "$W69" = "g3" ] && [ "$arm" = "Z" ]; then local PLAN=69cz P69=1; fi
  read -r ca cb mode bytes <<< "$(cell_spec "$cell")"
  [ -n "$ca" ] || { echo "UNKNOWN-CELL $cell" >> "$OUT"; return 0; }
  # Plan 43 sizes the cells itself (c2-100 is 600 MB and c1s-400 5 GB here); the cell names keep their scenario.
  [ "$P43" = 1 ] && bytes="$(p43_bytes "$cell")"
  local rowbytes=""
  [ "$P48" = 1 ] && { bytes="$(p48_bytes "$cell")"; rowbytes="$bytes"; }
  local tmo_env=()
  if [ "$P41D" = 1 ] && [ -n "$(p41d_bytes "$cell")" ]; then bytes="$(p41d_bytes "$cell")"; rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$(p41d_timeout "$cell")"); fi
  [ "$P52" = 1 ] && { bytes="$(p52_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 52 runs c8-100 only)" >> "$OUT"; return 0; }; }
  [ "$P53" = 1 ] && { bytes="$(p53_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 53 runs c8-100 and c1d-400 only)" >> "$OUT"; return 0; }; }
  [ "$P54B" = 1 ] && { bytes="$(p54b_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 54b runs c8-100 only)" >> "$OUT"; return 0; }; }
  [ "$P56" = 1 ] && { bytes="$(p56_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 56 runs c8-100, c2-100 and c1s-400 only)" >> "$OUT"; return 0; }; }
  [ "$P57" = 1 ] && { bytes="$(p57_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 57 runs c1s-400 (57a) and c1d-400 (57b) only)" >> "$OUT"; return 0; }; }
  [ "$P59" = 1 ] && { bytes="$(p59_bytes "$cell")"; rowbytes="$bytes"; [ -n "$bytes" ] || { echo "UNKNOWN-CELL $cell (plan 59 runs c2-100 only)" >> "$OUT"; return 0; }; }
  local p60_arm_env=""
  if [ "$P60" = 1 ]; then
    # Plans 60a / 60b: the row's bytes, timeout, hint and env from the one table (plan60.py armspec: "BYTES TIMEOUT HINT ENV..."); an unknown (cell, arm) is refused here, and HINT is set PER ROW (EVICT is Realtime).
    local p60_spec p60_tmo
    p60_spec="$(python3 ./plan60.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 60)" >> "$OUT"; return 0; }
    read -r bytes p60_tmo HINT p60_arm_env <<< "$p60_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p60_tmo")
  fi
  local p70_arm_env=""
  if [ "$P70" = 1 ]; then
    # Plan 70a: bytes, timeout, hint and env from the one table (plan70.py armspec: "BYTES TIMEOUT HINT ENV..."); an unknown (cell, arm) is refused here.
    local p70_spec p70_tmo
    p70_spec="$(python3 ./plan70.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 70)" >> "$OUT"; return 0; }
    read -r bytes p70_tmo HINT p70_arm_env <<< "$p70_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p70_tmo")
  fi
  [ "$P64" = 1 ] && { rowbytes="$bytes"; [ "$cell" = "c2-100" ] || { echo "UNKNOWN-CELL $cell (plan 64's stage R runs c2-100 only)" >> "$OUT"; return 0; }; }
  if [ "$P61" = 1 ]; then
    # Plans 61a / 61b: as plan 60 above, from plan61.py armspec (the cell must be the plan's: c3-25 at 61a, c2-100 at 61b).
    local p61_spec p61_tmo
    { [ "$PLAN" = "61a" ] && [ "$cell" = "c3-25" ]; } || { [ "$PLAN" = "61b" ] && [ "$cell" = "c2-100" ]; } || { echo "UNKNOWN-CELL $cell (plan $PLAN)" >> "$OUT"; return 0; }
    p61_spec="$(python3 ./plan61.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 61)" >> "$OUT"; return 0; }
    read -r bytes p61_tmo HINT p60_arm_env <<< "$p61_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p61_tmo")
  fi
  if [ "$P62" = 1 ]; then
    # Plans 62r0 / 62a: as plan 61 above, from plan62.py armspec (the one cell is c3j0-25).
    local p62_spec p62_tmo
    [ "$cell" = "c3j0-25" ] || { echo "UNKNOWN-CELL $cell (plan $PLAN)" >> "$OUT"; return 0; }
    p62_spec="$(python3 ./plan62.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 62)" >> "$OUT"; return 0; }
    read -r bytes p62_tmo HINT p60_arm_env <<< "$p62_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p62_tmo")
  fi
  local p51_arm_env="" p67_arm_env="" PERFDIR="$HERE"
  if [ "$P67" = 1 ]; then
    # Plan 67: bytes / timeout / hint / env from plan67.py armspec (the ONE table), the binary of the arm's seat, the tools tree of a pacer seat (its lib.sh forwards RWM_PERF_RATE_MBIT).
    local p67_spec p67_tmo p67_seat p67_bv p67_sv p67_tv
    p67_spec="$(python3 ./plan67.py armspec "$PLAN" "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan $PLAN)" >> "$OUT"; return 0; }
    read -r bytes p67_tmo HINT p67_arm_env <<< "$p67_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p67_tmo")
    p67_seat="$(python3 ./plan67.py seat "$arm")" || { echo "UNKNOWN-ARM $arm (plan 67: no seat)" >> "$OUT"; return 0; }
    p67_bv="LD_BIN_$p67_seat"; p67_sv="LD_SHA_$p67_seat"; p67_tv="LD_TOOLS_$p67_seat"
    RBIN="${!p67_bv:-}"; RWANT="${!p67_sv:-}"
    [ -z "${!p67_tv:-}" ] || PERFDIR="${!p67_tv}"
  fi
  local p69_arm_env=""
  if [ "$P69" = 1 ]; then
    # Plan 69 (stages K / A / RT / L / P): bytes / timeout / hint / env from plan69.py armspec (the ONE table) and the binary of the arm's seat (B is BASE-P in L and P).
    local p69_spec p69_tmo p69_seat p69_bv p69_sv
    p69_spec="$(python3 "$P69PY" armspec "$PLAN" "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan $PLAN)" >> "$OUT"; return 0; }
    read -r bytes p69_tmo HINT p69_arm_env <<< "$p69_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p69_tmo")
    p69_seat="$(python3 "$P69PY" seat "$PLAN" "$arm")" || { echo "UNKNOWN-ARM $arm (plan 69: no seat)" >> "$OUT"; return 0; }
    p69_bv="LD_BIN_$p69_seat"; p69_sv="LD_SHA_$p69_seat"
    RBIN="${!p69_bv:-}"; RWANT="${!p69_sv:-}"
    if [ -n "${ROWGRP:-}" ]; then
      # a randomised binary slot (plan_stack.py / plan_offbulk.py `order: randomised`): the row runs the group's fresh copy of its seat's binary (slots_install), which the sha check below pins to the seat's sha
      rowslot="$(python3 "$P69PY" slot "$PLAN" "$ROWGRP" "$arm")" || { echo "UNKNOWN-SLOT $arm group $ROWGRP (plan $PLAN)" >> "$OUT"; return 0; }
      RBIN="${LD_SLOT_ROOT:?LD_SLOT_ROOT (the slot root of a randomised order)}/slot-$rowslot/raptorpath"
    fi
  fi
  local prj_arm_env="" prj_blk="" blk_env=()
  if [ "$PRJ" = 1 ]; then
    # Leg-rejoin guard: bytes / timeout / hint / blackout / env from plan_rejoin.py armspec (the ONE table), the binary of the arm's seat. The blackout reaches perf_rwm_c.sh as RWM_BLACKOUT.
    local prj_spec prj_tmo prj_seat prj_bv prj_sv
    prj_spec="$(python3 "$RJPY" armspec "$PLAN" "$cell" "$arm" "$seed" "$rep")" || { echo "UNKNOWN-ARM $arm at $cell (plan $PLAN)" >> "$OUT"; return 0; }
    read -r bytes prj_tmo HINT prj_blk prj_arm_env <<< "$prj_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$prj_tmo"); blk_env=()
    [ "$prj_blk" = "-" ] || blk_env=(RWM_BLACKOUT="$prj_blk")      # stage R has no blackout ("-"): no RWM_BLACKOUT reaches perf_rwm_c.sh, no injector runs, no stamp file is read
    [ "$prj_blk" = "-" ] || [ "${LD_NEIGH_PIN:-0}" != 1 ] || [ "${RJ_SESSION:-}" != rejoin-5 ] || blk_env+=(LD_NEIGH_PIN=1)      # rejoin-5 neighbour pin (blackout_inject.py --neigh-pin): the session's own switch only, on a blackout row only (the scrub line above removes any other)
    prj_seat="$(python3 "$RJPY" seat "$arm")" || { echo "UNKNOWN-ARM $arm (plan $PLAN: no seat)" >> "$OUT"; return 0; }
    prj_bv="LD_BIN_$prj_seat"; prj_sv="LD_SHA_$prj_seat"
    RBIN="${!prj_bv:-}"; RWANT="${!prj_sv:-}"
    if [ -n "${ROWGRP:-}" ]; then
      # a randomised binary slot (plan_rejoin.py slot: the stack's design under ORDER_SEED): the row runs the group's fresh copy of its seat's binary (slots_installrj), which the sha check below pins to the seat's sha
      rowslot="$(python3 "$RJPY" slot "$PLAN" "$ROWGRP" "$arm")" || { echo "UNKNOWN-SLOT $arm group $ROWGRP (plan $PLAN)" >> "$OUT"; return 0; }
      RBIN="${LD_SLOT_ROOT:?LD_SLOT_ROOT (the slot root of a randomised order)}/slot-$rowslot/raptorpath"
    fi
  fi
  if [ "$P68" = 1 ]; then
    # Plan 68: the row's bytes, timeout, hint and env from plan68.py armspec; B<cell> runs the BASE seat's binary, R<cell> / G<cell> the CAND's (an UNBUILT cell is refused here).
    local p68_spec p68_tmo
    p68_spec="$(python3 ./plan68.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 68)" >> "$OUT"; return 0; }
    read -r bytes p68_tmo HINT p51_arm_env <<< "$p68_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p68_tmo")
    [ "$(python3 ./plan68.py seat "$arm")" != BASE ] || { RBIN="$BIN_BASE"; RWANT="$WANT_BASE"; }      # the seat from plan68.py: B, X and Y arms run the BASE seat (68u / 68v put bbr_rs and GATE arms on it)
  elif [ "$P63" = 1 ]; then
    # Plan 63: the row's bytes, timeout, hint and env from plan63.py armspec (plan 51e's spec for the arm without its seat prefix); C<arm> runs the CONTROL (BASE) binary, F<arm> the CAND.
    local p63_spec p63_tmo
    p63_spec="$(python3 ./plan63.py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan 63)" >> "$OUT"; return 0; }
    read -r bytes p63_tmo HINT p51_arm_env <<< "$p63_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p63_tmo")
    case "$arm" in C*) RBIN="$BIN_BASE"; RWANT="$WANT_BASE" ;; esac
  fi
  if [ "$P51" = 1 ] || [ "$P51E" = 1 ]; then
    # Plans 51 / 51e: the row's bytes, timeout, hint and env from the one table (plan51.py / plan51e.py armspec: "BYTES TIMEOUT HINT ENV..."); an unknown (cell, arm) is refused here, HINT is set PER ROW.
    local p51_spec p51_tmo p51_py=plan51.py
    [ "$P51E" = 1 ] && p51_py=plan51e.py
    p51_spec="$(python3 ./$p51_py armspec "$cell" "$arm")" || { echo "UNKNOWN-ARM $arm at $cell (plan $PLAN)" >> "$OUT"; return 0; }
    read -r bytes p51_tmo HINT p51_arm_env <<< "$p51_spec"
    rowbytes="$bytes"; tmo_env=(RWM_PERF_TIMEOUT_S="$p51_tmo")
  fi
  { [ "$P57A" = 1 ] && [ "$cell" != "c1s-400" ]; } && { echo "UNKNOWN-CELL $cell (plan 57a runs c1s-400 only)" >> "$OUT"; return 0; }
  { [ "$P57B" = 1 ] && [ "$cell" != "c1d-400" ]; } && { echo "UNKNOWN-CELL $cell (plan 57b runs c1d-400 only)" >> "$OUT"; return 0; }
  local name="$cell-$arm"
  local arm_env=()
  local p38store="" variant="${6:-}" evt_env=()
  if [ "$P38" = 1 ]; then p38store="${knee:-def}"; knee=""; name="$cell@$p38store-$arm"; fi
  if [ "$P46" = 1 ]; then
    # Plan 46: the event variant names the row (SLOW / FAST / SLOW500 / C1D) and sets the injector; rep 0 = a check row (qdisc captures).
    p38store="${knee:-def}"; knee=""; name="$cell@$p38store-$arm-$variant"
    evt_env=(RWM_EVENT="$(python3 ./place46_parse.py event "$variant")")
    [ "$rep" = "0" ] && evt_env+=(RWM_EVENT_QDISC=1)
  fi
  local diag_off=0
  if [ "$P69" = 1 ]; then
    read -r -a arm_env <<< "$p69_arm_env"      # plan69.py armspec: the stage cell's env (rho = 1, the pacing rate), then the arm's (B none, G bbr_rs + the gate, R4 bbr_rs, Z none)
    # plan 69c stage D: the -off arms carry the battery's own token LD_DIAGS=off (plan69.DIAGS_OFF); it is consumed here and never reaches the driver
    local _ae=() _tk
    for _tk in "${arm_env[@]}"; do if [ "$_tk" = "LD_DIAGS=off" ]; then diag_off=1; else _ae+=("$_tk"); fi; done
    arm_env=("${_ae[@]}")
  elif [ "$PRJ" = 1 ]; then
    read -r -a arm_env <<< "$prj_arm_env"      # plan_rejoin.py armspec: RWM_PERF_RATE_MBIT=6 (offered load) at the outage stages, none at stage R; RWM_QUIC_CC=bbr RWM_HOFF_GATE=0 on stage R's legacy arms BL / SL
  elif [ "$P67" = 1 ]; then
    read -r -a arm_env <<< "$p67_arm_env"      # plan67.py armspec: RWM_STORE_PATH_POOL=<pool> (the pool block), RWM_SUCC_DUMP=1 (the dump twins), plan 51e's PM env (R2: RWM_SLAW first, RWM_C_RELIABLE=0, RWM_PERF_RATE_MBIT=35)
  elif [ "$P51" = 1 ] || [ "$P51E" = 1 ] || [ "$P63" = 1 ]; then
    read -r -a arm_env <<< "$p51_arm_env"      # plan51.py: RWM_DELTA=<v> on a numeric arm, nothing on a named-hint arm; plan51e.py: RWM_SLAW first, RWM_C_RELIABLE=0, RWM_PERF_RATE_MBIT on PL / PM
  elif [ "$P70" = 1 ]; then
    read -r -a arm_env <<< "$p70_arm_env"      # plan70.arm_env: RWM_QUIC_CC=bbr_rs on RP / BRS, RWM_STORE_PATH_POOL (not at 2048), RWM_STORE=<n> on BRS
  elif [ "$P60" = 1 ] || [ "$P61" = 1 ] || [ "$P62" = 1 ]; then
    read -r -a arm_env <<< "$p60_arm_env"      # plan60.arm_env: RWM_SLAW first, the pool knob (not at the shipped 2048), the EVICT switches
  elif [ "$P57" = 1 ]; then
    # Plans 57a / 57b (place38_parse.ARM57A / POOLS57B are the scorer's copy; test_pool57.py asserts it). The pool AND burst echo is checked by the parser against the [GATES] lines on both ends.
    case "$arm" in
      B64_512) [ "$P57A" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 57a only)" >> "$OUT"; return 0; }
          arm_env=(RWM_STORE_PATH_POOL=512 RWM_EMIT_BURST=64) ;;
      B64_448) [ "$P57A" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 57a only)" >> "$OUT"; return 0; }
          arm_env=(RWM_STORE_PATH_POOL=448 RWM_EMIT_BURST=64) ;;
      B256_512) [ "$P57A" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 57a only)" >> "$OUT"; return 0; }
          arm_env=(RWM_STORE_PATH_POOL=512 RWM_EMIT_BURST=256) ;;
      P[0-9]*) [ "$P57B" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 57b only)" >> "$OUT"; return 0; }
          p57pool="${arm#P}"
          [[ "$p57pool" =~ ^[0-9]+$ ]] || { echo "UNKNOWN-ARM $arm (plan 57b: P<pool>)" >> "$OUT"; return 0; }
          [ "$p57pool" = "2048" ] || arm_env=(RWM_STORE_PATH_POOL="$p57pool") ;;
      *) echo "UNKNOWN-ARM $arm" >> "$OUT"; return 0 ;;
    esac
  elif [ "$P59" = 1 ]; then
    # Plan 59 (place38_parse.ARM59 is the scorer's copy): the evicting seat = RWM_C_RELIABLE=0 (perf_rwm_c.sh drops --window-reliable) on the shipped-default unified machine (RWM_UNIFIED is on by default: nothing is set) at the Realtime hint ($HINT).
    case "$arm" in
      EVICT) arm_env=(RWM_C_RELIABLE=0) ;;      # RWM_UNIFIED / RWM_UNIFIED_SHED are on by default (gates.rs env_flag(.., true)): the arm sets NOTHING for them (an ambient value is scrubbed); the [GATES] echo is the witness
      *) echo "UNKNOWN-ARM $arm (plan 59: EVICT)" >> "$OUT"; return 0 ;;
    esac
  else
  case "$arm" in
    MAIN) ;;
    S[0-9]*) arm_env=(RWM_STORE="${arm#S}") ;;
    DEF[0-9]*) arm_env=(RWM_STORE="${arm#DEF}") ;;
    BRS[0-9]*) arm_env=(RWM_QUIC_CC=bbr_rs RWM_STORE="${arm#BRS}") ;;
    CAP[0-9]*|NOCAP[0-9]*)
          [ "$PLAN" = "36" ] || [ "$PLAN" = "40" ] || { echo "UNKNOWN-ARM $arm (plan 36/40 only)" >> "$OUT"; return 0; }
          arm_env=(RWM_STORE="${arm##*[A-Z]}") ;;
    WIRE) [ "$P38" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 38/41 only)" >> "$OUT"; return 0; }
          arm_env=(RWM_PLACE_WIRE=1) ;;
    BASE) { [ "$P41" = 1 ] || [ "$P46" = 1 ]; } || { echo "UNKNOWN-ARM $arm (plan 41/41b/46 only)" >> "$OUT"; return 0; }
          RBIN="$BIN_BASE"; RWANT="$WANT_BASE" ;;
    SL) [ "$PLAN" = "43" ] || { echo "UNKNOWN-ARM $arm (plan 43 only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle) ;;
    SH) [ "$PLAN" = "43" ] || { echo "UNKNOWN-ARM $arm (plan 43 only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle "RWM_ORACLE_HOLD=$(p43_h "$cell"):15") ;;
    SL-B0) [ "$PLAN" = "43" ] || { echo "UNKNOWN-ARM $arm (plan 43 only)" >> "$OUT"; return 0; }
        [ "$cell" = "c2-100" ] || { echo "UNKNOWN-ARM $arm at $cell (c2-100 only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle RWM_ORACLE_BRAKE_OFFSET_US=2470) ;;
    SL-G12) [ "$PLAN" = "43" ] || { echo "UNKNOWN-ARM $arm (plan 43 only)" >> "$OUT"; return 0; }
        [ "$cell" = "c2-100" ] || { echo "UNKNOWN-ARM $arm at $cell (c2-100 only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle RWM_ORACLE_GAIN=1.2) ;;
    SL-T) [ "$PLAN" = "43b" ] || { echo "UNKNOWN-ARM $arm (plan 43b only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle "RWM_ORACLE_GAIN=$G43B" "RWM_ORACLE_BRAKE_OFFSET_US=$TAU43B") ;;
    SH-T) [ "$PLAN" = "43b" ] || { echo "UNKNOWN-ARM $arm (plan 43b only)" >> "$OUT"; return 0; }
        arm_env=(RWM_STORE_LAW=oracle "RWM_ORACLE_GAIN=$G43B" "RWM_ORACLE_BRAKE_OFFSET_US=$TAU43B" "RWM_ORACLE_HOLD=$(p43_h "$cell"):15") ;;
    W0|W05|WDER) [ "$P52" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 52 only)" >> "$OUT"; return 0; }
          RBIN="$BIN_BASE"; RWANT="$WANT_BASE"
          case "$arm" in W0) arm_env=(RWM_PLACE_WDIV=0) ;; W05) arm_env=(RWM_PLACE_WDIV=0.5) ;; WDER) arm_env=(RWM_PLACE_WDIV_DERIVED=1) ;; esac ;;
    CANDS|BASES|CW0) [ "$P53" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 53 only)" >> "$OUT"; return 0; }
          # CANDS = CAND's binary + RWM_RECOV_SNAPVER=1, BASES = BASE's binary + RWM_RECOV_SNAPVER=1, CW0 = CAND's binary + RWM_PLACE_WDIV=0 (place38_parse.ARM_ENV53 is the scorer's copy).
          case "$arm" in
            CANDS) arm_env=(RWM_RECOV_SNAPVER=1) ;;
            BASES) arm_env=(RWM_RECOV_SNAPVER=1); RBIN="$BIN_BASE"; RWANT="$WANT_BASE" ;;
            CW0)   arm_env=(RWM_PLACE_WDIV=0) ;;
          esac ;;
    B2048|B1024|B640|L2048|L1024|L640) [ "$P54B" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 54b only)" >> "$OUT"; return 0; }
          # B* = the BASE seat (cand54), L* = the CAND seat (levb54); the controls (2048) set nothing: the default is the registered 2048 and an ambient value is scrubbed below
          # (place38_parse.ARM_POOL54 is the scorer's copy; test_pool54.py asserts it). The pool is checked against the [GATES] echo and pool_per_path by the parser.
          case "$arm" in B*) RBIN="$BIN_BASE"; RWANT="$WANT_BASE" ;; esac
          case "$arm" in *1024) arm_env=(RWM_STORE_PATH_POOL=1024) ;; *640) arm_env=(RWM_STORE_PATH_POOL=640) ;; esac ;;
    P[0-9]*) [ "$P56" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 56 only)" >> "$OUT"; return 0; }
          # P<pool> = RWM_STORE_PATH_POOL=<pool>, set at every pool but the shipped 2048 (the c8 control is 640, so it IS set); P<pool>D adds RWM_SUCC_DUMP=1 (RWM_SUCC_DUMP_MAX stays at its
          # default 200 000). place38_parse.POOLS56 / arm_pool56 are the scorer's copy; the pool is checked against the [GATES] echo and pool_per_path by the parser.
          p56pool="${arm#P}"; p56dump=0
          case "$p56pool" in *D) p56dump=1; p56pool="${p56pool%D}" ;; esac
          [[ "$p56pool" =~ ^[0-9]+$ ]] || { echo "UNKNOWN-ARM $arm (plan 56: P<pool>[D])" >> "$OUT"; return 0; }
          [ "$p56pool" = "2048" ] || arm_env=(RWM_STORE_PATH_POOL="$p56pool")
          [ "$p56dump" = 1 ] && arm_env+=(RWM_SUCC_DUMP=1) ;;
    RB|RC) [ "$P64" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 64 only)" >> "$OUT"; return 0; }
          # RB = the BASE seat's binary, RC = the CAND seat's (plan64.SEAT_OF is the scorer's copy); neither sets any env: the row differs by binary alone
          [ "$arm" = "RB" ] && { RBIN="$BIN_BASE"; RWANT="$WANT_BASE"; } ;;
    CAND) [ "$PCAND" = 1 ] || { echo "UNKNOWN-ARM $arm (plan 41c/46/48 only)" >> "$OUT"; return 0; }
          [ "$P48" = 1 ] && arm_env=(RWM_QUIC_CC=bbr_rs)
          [ "$W69" = "g1" ] && arm_env=(RWM_QUIC_CC=bbr_rs RWM_HOFF_GATE=1)      # plan 69 G1: the CAND arm is G (plan69.G_CAND_ENV is the table's copy; test_plan69 asserts it); G2 sets nothing: the CAND arm is Z (quinn's BBR, no gate)
          [ "$W69" = "g3" ] && arm_env=(RWM_QUIC_CC=bbr_rs)      # plan 69c G3: the CAND arm is R4, the controller alone (the gate unset); plan69.G_CAND_ENV["g3"] is the table's copy
          [ "${LD_OB:-}" = 1 ] && [ "$W69" = "g2" ] && [ -n "${LD_OB_ARM_ENV:-}" ] && read -r -a arm_env <<< "$LD_OB_ARM_ENV"      # the off-Bulk guard's stage G of a default-off change: the CAND arm carries the registered arm env token
          ;;
    PWR) arm_env=(RWM_STORE_LAW=power) ;;
    KNEE) [[ "$knee" =~ ^[0-9]+$ ]] || { echo "UNKNOWN-KNEE $cell '$knee'" >> "$OUT"; return 0; }
          arm_env=(RWM_STORE="$knee") ;;
    *) echo "UNKNOWN-ARM $arm" >> "$OUT"; return 0 ;;
  esac
  fi
  [ "$P38" = 1 ] && [ "$P70" != 1 ] && [ "$p38store" != "def" ] && arm_env+=(RWM_STORE="$p38store")      # plan 70: armspec already carries RWM_STORE=<n>
  # Plan 43: every arm, MAIN included, carries the cell's L list (MAIN's readout computes the counterfactual ask from it).
  if [ "$P43" = 1 ]; then
    [ -n "$(p43_l "$cell")" ] || { echo "UNKNOWN-CELL $cell (plan 43)" >> "$OUT"; return 0; }
    arm_env+=("RWM_ORACLE_L_DGPS=$(p43_l "$cell")")
  fi
  for attempt in $(seq 1 "$TRIES"); do
    # A binary that vanished from tmpfs stops the battery: never run it off disk (that is VOID-ONDISK).
    if [ ! -x "$RBIN" ]; then
      _lb_say "ABORT-BIN $name s$seed rep=$rep: $RBIN is missing or not executable -- battery stopped"; exit 5
    fi
    sha="$(sha256sum "$RBIN" | cut -d' ' -f1)"
    if [ "$sha" != "$RWANT" ]; then
      _lb_say "ABORT-SHA $name s$seed rep=$rep: $sha != $RWANT -- battery stopped"; exit 5
    fi
    echo "=== rep=$rep seed=$seed cell=$cell arm=$arm attempt=$attempt pipeline=window hint=$HINT spec=$ca/$cb/$mode bytes=$bytes arm_env='${arm_env[*]}' bin=$RBIN sha=${sha:0:16} $(date -u +%T)" >> "$OUT"
    rm -f "$TMPD/rwm-c.log" "$TMPD/rwm-s.log" "$TMPD/ld-drv.out" "$TMPD/rwm-evt.txt" "$TMPD/rwm-evtq.txt" "$TMPD/rwm-wire.txt" "$TMPD/rwm-blk.txt" "$TMPD/rwm-blk.err"
    # Plan 36: the CAP arm's pcap dir on tmpfs (fresh per attempt); NOCAP and the other plans set no RWM_PCAP_DIR.
    pdir="$OUTDIR/pcap/${name}-s${seed}-r${rep}-a$(( attempt + ATTEMPT_OFF ))"
    cap_env=()
    # Plan 36 c1d rows also read the server's [RDIAG] (mu_R split by active legs; status 36 amendment 3).
    [ "$PLAN" = "36" ] && [ "$cell" = "c1d-400" ] && cap_env+=(RWM_RDIAG=1)
    if { [ "$PLAN" = "36" ] || [ "$PLAN" = "40" ]; } && [[ "$arm" == CAP* ]]; then rm -rf "$pdir"; mkdir -p "$pdir"; cap_env=(RWM_PCAP_DIR="$pdir"); fi
    # the diagnostics switch (plan 69c stage D): a diagnostics-off row runs without RWM_DIAG, RWM_RDIAG and RWM_RTOBS (RWM_GEN=0 stays: it is the driver-mode sentinel); every other row's env line is unchanged
    diag_env=(RWM_DIAG=1); diag_scrub=(); instr_env=("${INSTR_ENV[@]}")
    if [ "$diag_off" = 1 ]; then
      diag_env=(); diag_scrub=(-u RWM_DIAG); instr_env=()
      for _tk in "${INSTR_ENV[@]}"; do case "$_tk" in RWM_RTOBS=*|RWM_RDIAG=*) ;; *) instr_env+=("$_tk") ;; esac; done
    fi
    cot_b=$(( $(pgrep -xc cargo) + $(pgrep -xc rustc) ))
    io_b=$(io_full10)
    procs_b=$(procs_running)
    t0=$(date +%s)
    cd "$PERFDIR" || { _lb_say "ABORT-BIN $name: no tools dir $PERFDIR"; exit 5; }      # plan 67: a pacer seat's own tools tree; every other row: $HERE (a no-op)
    env -u RWM_EST_CADENCE -u RWM_POOL_ANCHOR -u RWM_EMIT_BATCH -u RWM_EMIT_BURST \
        -u RWM_RTOBS -u RWM_ACKDIAG -u RWM_LOOPDIAG -u RWM_IO_RT -u RWM_STORE_PATHS \
        -u RWM_PLAIN_RS -u RWM_STORE -u RWM_QUIC_CC -u RWM_STORE_LAW -u RWM_RDIAG -u RWM_PCAP_DIR -u RWM_PLACE_WIRE -u RWM_TEST_PLACE_HOLD -u RWM_PLACE_WDIV -u RWM_PLACE_WDIV_DERIVED -u RWM_RECOV_SNAPVER -u RWM_STORE_PATH_POOL -u RWM_SUCC_DUMP -u RWM_SUCC_DUMP_MAX -u RWM_UNIFIED -u RWM_UNIFIED_SHED -u RWM_C_RELIABLE -u RWM_SLAW -u RWM_THREE_TERM -u RWM_PLACE_T -u RWM_HOFF_GATE -u RWM_BBR_PROBERTT_ROUNDS -u RWM_BBRRS_IDLE_RESTART -u RWM_BBRRS_PROBERTT_NOFULL -u RWM_HOFF_QWIN_AFTER -u RWM_FATE_SPAN -u RWM_TAPER_CADENCE -u RWM_HOFF_TIMER_WANTED -u RWM_HOFF_TIMER_FOLLOW \
        -u RWM_ORACLE_L_DGPS -u RWM_ORACLE_HOLD -u RWM_ORACLE_DIAG -u RWM_ORACLE_GAIN -u RWM_ORACLE_BRAKE_OFFSET_US \
        -u RWM_WIRE_SAMPLE -u RWM_WIRE_SAMPLE_S -u RWM_EVENT -u RWM_EVENT_QDISC -u RWM_EVENT_ONSET_S -u RWM_EVENT_HOLD_S -u RWM_RTT_DUMP -u RWM_RTT_DUMP_MAX -u RWM_NETEM_WITNESS \
        "${SCRUB_DEFAULT_OFF[@]}" "${diag_scrub[@]}" "${SCRUB_EXTRA[@]}" "${MACHINE_ENV[@]}" "${arm_env[@]}" "${evt_env[@]}" "${RDIAG_ENV[@]}" "${cap_env[@]}" "${blk_env[@]}" \
        SEED="$seed" RWM_GEN=0 "${diag_env[@]}" "${instr_env[@]}" "${tmo_env[@]}" \
        RWM_C_PIPELINE=window RWM_BIN="$RBIN" \
      bash perf_rwm_c.sh "$ca" "$cb" "$HINT" "$bytes" 1 "$mode" > "$TMPD/ld-drv.out" 2>&1
    rc=$?
    cd "$HERE" || exit 3
    wall=$(( $(date +%s) - t0 ))
    cot_a=$(( $(pgrep -xc cargo) + $(pgrep -xc rustc) ))
    io_a=$(io_full10)
    procs_a=$(procs_running)
    io_max=$(awk -v a="$io_b" -v b="$io_a" 'BEGIN{print (a>b)?a:b}')
    echo "COTENANT $name s$seed rep=$rep before=$cot_b after=$cot_a load=$(cut -d" " -f1-3 "$PROCFS"/loadavg)" >> "$OUT"
    echo "IOPRESSURE $name s$seed rep=$rep full_avg10_before=$io_b full_avg10_after=$io_a $(grep '^full' "$PROCFS"/pressure/io)" >> "$OUT"
    echo "PROCS $name s$seed rep=$rep procs_running_before=$procs_b procs_running_after=$procs_a" >> "$OUT"
    grep -aE "$KEEP_PAT" "$TMPD/ld-drv.out" >> "$OUT" || true
    if [ "$P67" = 1 ]; then
      # The test-seams twins' account lines live in the endpoint logs, not in the driver output: keep the sender's last periodic [ACCT] line, its final=1 line (a killed sender has none) and the receiver's [ACCT-RX]
      # in the ledger itself (the section 64 [SYMSZ] lesson: a witness only in the raw log is not on record).
      { sed 's/\x1b\[[0-9;]*m//g' "$TMPD/rwm-c.log" 2>/dev/null | grep -aF '[ACCT] ' | grep -av 'final=1' | tail -n 1 | sed 's/^/ACCT-KEPT side=cli kind=periodic /'
        sed 's/\x1b\[[0-9;]*m//g' "$TMPD/rwm-c.log" 2>/dev/null | grep -aF '[ACCT] ' | grep -a 'final=1' | tail -n 1 | sed 's/^/ACCT-KEPT side=cli kind=final /'
        sed 's/\x1b\[[0-9;]*m//g' "$TMPD/rwm-s.log" 2>/dev/null | grep -aF '[ACCT-RX]' | tail -n 1 | sed 's/^/ACCT-KEPT side=srv kind=rx /'; } >> "$OUT" || true
    fi
    echo "RUNTIME $name s$seed rep=$rep attempt=$attempt ${wall}s rc=$rc" >> "$OUT"
    [ "$rc" = "0" ] || echo "ABORT-RC $name s$seed rep=$rep rc=$rc (row void, battery goes on)" >> "$OUT"
    local base="$DDIR/${name}-s${seed}-r${rep}-a$(( attempt + ATTEMPT_OFF ))"      # ATTEMPT_OFF: plan 56's replacement run keeps the VOID row's logs (a1, a2) and writes a11, a12
    cp "$TMPD/ld-drv.out" "$base-drv.out" 2>/dev/null || true
    cp "$TMPD/rwm-c.log" "$base-c.log" 2>/dev/null || true
    cp "$TMPD/rwm-s.log" "$base-s.log" 2>/dev/null || true
    cp "$TMPD/rwm-evt.txt" "$base-evt.txt" 2>/dev/null || true
    cp "$TMPD/rwm-evtq.txt" "$base-evtq.txt" 2>/dev/null || true
    cp "$TMPD/rwm-wire.txt" "$base-wire.txt" 2>/dev/null || true
    if [ "$PRJ" = 1 ]; then      # the injector's stamp file (and its stderr) is the row's record of the blackout: kept beside the logs, its [BLACKOUT] lines (not the [DIAGSEEN] ones) into the ledger
      cp "$TMPD/rwm-blk.txt" "$base-blk.txt" 2>/dev/null || true
      cp "$TMPD/rwm-blk.err" "$base-blk.err" 2>/dev/null || true
      grep -aF '[BLACKOUT]' "$TMPD/rwm-blk.txt" 2>/dev/null | sed "s/^/BLK-KEPT $name s$seed rep=$rep /" >> "$OUT" || true
    fi
    if [ "$rc" = "0" ] && ! grep -aq '"summary"' "$TMPD/rwm-c.log" 2>/dev/null \
        && [ "$attempt" -lt "$TRIES" ]; then
      echo "RUN-RETRY $name s$seed rep=$rep attempt=$attempt (no summary)" >> "$OUT"
      continue
    fi
    break
  done
  if [ "$rc" = "0" ] && ! grep -aq '"summary"' "$TMPD/rwm-c.log" 2>/dev/null; then
    echo "ABORT-BRINGUP $name s$seed rep=$rep after $TRIES attempts: NO_DATA" >> "$OUT"
  fi
  [ $(( cot_b + cot_a )) -gt 0 ] && cot=1
  ondisk=0
  case "$RBIN" in "$DEVSHM"/*) ;; *) ondisk=1 ;; esac
  case "$OUTDIR" in "$DEVSHM"/*) ;; *) ondisk=1 ;; esac
  local parser=./loopdiag_parse.py
  [ "$P38" = 1 ] && parser=./place38_parse.py
  [ "$P43" = 1 ] && parser=./place43_parse.py
  [ "$P46" = 1 ] && parser=./place46_parse.py
  [ "$PRJ" = 1 ] && parser="$RJSC"      # leg-rejoin guard: the row parser takes the plan from LD_PLAN, reads LD_SHA_<SEAT> and LD_BLK, prints RJROW
  [ "$P69" = 1 ] && parser="$P69SC"      # plan 69 stages K / A / RT / L / P: the row parser reads LD_SHA_<SEAT>, prints P69ROW
  [ "$P67" = 1 ] && parser=./s67_score.py      # plan 67: the row parser takes the plan from LD_PLAN, reads LD_SHA_<SEAT>, prints P67ROW
  if LD_PLAN="$PLAN" LD_MACHINE="$MACHINE" LD_ROW_SLOT="$rowslot" LD_ROW_BIN="${rowslot:+$RBIN}" LD_ROW_BYTES="$rowbytes" LD_ONDISK="$ondisk" LD_IO_FULL10="$io_max" LD_IO_B="$io_b" LD_IO_A="$io_a" LD_PROCS_B="$procs_b" LD_PROCS_A="$procs_a" LD_PCAP_DIR="$pdir" LD_TABLE_DIR="$OUTDIR/tables" P38_STORE="${p38store:-def}" \
      P46_VARIANT="$variant" LD_BLK="$base-blk.txt" LD_EVT="$base-evt.txt" LD_EVTQ="$base-evtq.txt" \
      python3 "$parser" row "$cell" "$arm" "$seed" "$rep" "$rc" "$wall" \
      "$TMPD/ld-drv.out" "$TMPD/rwm-c.log" "$TMPD/rwm-s.log" "$cot" "$sha" >> "$OUT" 2>&1; then
    # Scored (summary in the ledger, per-skb tables kept): only now do the pcaps go.
    { [ "$PLAN" = "36" ] || [ "$PLAN" = "40" ]; } && rm -rf "$OUTDIR/pcap/${name}-s${seed}-r${rep}-"a*
  else
    echo "LDROW-PARSE-FAIL $name s$seed rep=$rep (pcaps kept under $OUTDIR/pcap)" >> "$OUT"
  fi
  # ADR-0086 common row witness: the [GATES] RWM_HOFF_GATE and the controller echo of both endpoints must be the declared machine's (plus the arm's own env).
  # The ledger line is the VOID: a scorer drops the row it names.
  python3 ./machine_witness.py check "$MACHINE" "$TMPD/rwm-c.log" "$TMPD/rwm-s.log" "${arm_env[@]}" >> "$OUT" 2>&1     || echo "VOID-MACHINE-ROW $name s$seed rep=$rep machine=$MACHINE" >> "$OUT"
  # Plan 62: the live qdisc of both legs, before and after this row's transfer, must read delay 20 ms with no jitter term (plan62.py netem; the first row's pre and the last row's post are two of these reads).
  # A harness fault stops the launch (ABORT-NETEM): nothing is scored, the launch is repaired and re-run.
  if [ "$P62" = 1 ] && ! python3 ./plan62.py netem "$TMPD/ld-drv.out" >> "$OUT" 2>&1; then
    echo "ABORT-NETEM $name s$seed rep=$rep: the live qdisc is not delay 20 ms with no jitter term on both legs before and after the row" >> "$OUT"
    _lb_say "ABORT-NETEM $name s$seed rep=$rep -- battery stopped"; exit 5
  fi
  # A dead injection (a tc call failed) stops the session (ABORT-INJECT, status 46).
  if [ "$P46" = 1 ] && tail -n 3 "$OUT" | grep -q '^ABORT-INJECT'; then
    _lb_say "ABORT-INJECT $name s$seed rep=$rep -- battery stopped"; exit 5
  fi
}

echo "=== LOOP-DIAG BATTERY tag=$TAG smoke=${LD_SMOKE:-0} $(date -u +%FT%TZ)" >> "$OUT"
echo "=== binary $BIN sha256 $WANT" >> "$OUT"
{ [ "$P41" = 1 ] || [ "$P46" = 1 ] || [ "$P63" = 1 ]; } && echo "=== binary-base $BIN_BASE sha256 $WANT_BASE" >> "$OUT"
# Plan 67 (stages A / R1 / R2 / pool / dump, and stage G: plan 41d with LD_WITNESS67): the drop state rides IN the ledger (s67_score.py reads it, the environment is only its fallback), so a pulled ledger scores on the host exactly as on the VM
if [ "$P69" = 1 ] || [ -n "$W69" ]; then echo "LD-PLAN69 plan=$PLAN${W69:+ stage=$W69} seats=${LD_SEATS69:-}" >> "$OUT"; fi
if [ "$PRJ" = 1 ]; then echo "LD-PLANRJ plan=$PLAN seats=${LD_SEATSRJ:-}" >> "$OUT"; fi
if [ "$P67" = 1 ] || [ -n "$W67" ]; then echo "LD-PLAN67 plan=$PLAN${W67:+ stage=$W67} drop_s2=${LD_DROP_S2:-0}" >> "$OUT"; fi
echo "=== env RWM_GEN=0 RWM_DIAG=1 ${INSTR_ENV[*]} bulk window runs=1; machine=$MACHINE (${MACHINE_ENV[*]:-no pin: the shipped default}; an arm's own value wins; ADR-0086); every arm env -u RWM_HOFF_TIMER_WANTED RWM_HOFF_TIMER_FOLLOW RWM_EST_CADENCE RWM_POOL_ANCHOR RWM_EMIT_BATCH RWM_EMIT_BURST RWM_RTOBS RWM_ACKDIAG RWM_LOOPDIAG RWM_IO_RT RWM_STORE_PATHS RWM_PLAIN_RS RWM_STORE RWM_QUIC_CC RWM_STORE_LAW RWM_RDIAG RWM_PCAP_DIR RWM_UNIFIED RWM_UNIFIED_SHED RWM_C_RELIABLE RWM_SLAW RWM_THREE_TERM RWM_SUCC_DUMP RWM_SUCC_DUMP_MAX RWM_STORE_PATH_POOL RWM_PLACE_T RWM_HOFF_GATE RWM_BBR_PROBERTT_ROUNDS RWM_BBRRS_IDLE_RESTART RWM_BBRRS_PROBERTT_NOFULL RWM_HOFF_QWIN_AFTER RWM_FATE_SPAN RWM_TAPER_CADENCE; plan=$PLAN witness54=$W54 (plan 36: no ACKDIAG/LOOPDIAG; CAP<n> sets RWM_PCAP_DIR=<pcap dir>) (plan 34 adds RWM_RDIAG=1); S<n>/DEF<n> set RWM_STORE=<n>, BRS<n> sets RWM_QUIC_CC=bbr_rs RWM_STORE=<n>, PWR sets RWM_STORE_LAW=power, KNEE sets RWM_STORE=<cell knee>" >> "$OUT"
[ "${#SCRUB_EXTRA[@]}" -gt 0 ] && echo "=== scrub (plans 51 / 51e) ${SCRUB_EXTRA[*]}" >> "$OUT"
lscpu | grep -E 'Model name|Flags|^CPU\(s\)' | head -3 >> "$OUT" || true

# ── plan 27 ───────────────────────────────────────────────────────────────
plan27() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local smoke="$1" b seed rep cell fam n i order first second spec
  local -a grid
  declare -A GRID27=([c1s-400]="192 256 384 512 768 1024 1536 2048" [c2-100]="64 96 128 192 256 384 512 1024"
                     [c1d-400]="384 512 768 1024 1536 2048 3072 4096" [c8-100]="128 192 256 384 512 768 1024 2048")
  if [ "$smoke" = "1" ]; then
    run_one c2-100 BRS192 42 1
    run_one c8-100 DEF512 42 1
    return 0
  fi
  b=0
  for spec in "42 1" "7 1"; do
    read -r seed rep <<< "$spec"
    for cell in c2-100 c1s-400 c8-100 c1d-400; do
      read -r -a grid <<< "${GRID27[$cell]}"
      if [ $(( b % 2 )) -eq 0 ]; then order=("${grid[@]}"); first=DEF; second=BRS
      else
        order=(); for (( i=${#grid[@]}-1; i>=0; i-- )); do order+=("${grid[$i]}"); done
        first=BRS; second=DEF
      fi
      for fam in "$first" "$second"; do
        for n in "${order[@]}"; do run_one "$cell" "$fam$n" "$seed" "$rep"; done
      done
    done
    echo "BLOCK-COMPLETE rep=$rep seed=$seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    b=$(( b + 1 ))
  done
  BLOCK=$b
}

# ── plan 29 ───────────────────────────────────────────────────────────────
# The plan table is loopdiag_parse.py `plan29` (read into an array first, so no
# command inside run_one can eat the table from stdin).
plan29() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep knee prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan29 smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN29 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan29)
    [ "${#tbl[@]}" -eq 36 ] || { echo "ABORT-PLAN29 table has ${#tbl[@]} rows (36)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep knee <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep" "$knee"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 34 ───────────────────────────────────────────────────────────────
plan34() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan34 smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN34 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan34)
    [ "${#tbl[@]}" -eq 39 ] || { echo "ABORT-PLAN34 table has ${#tbl[@]} rows (39)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 36 ───────────────────────────────────────────────────────────────
plan36() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan36 smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN36 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan36)
    [ "${#tbl[@]}" -eq 58 ] || { echo "ABORT-PLAN36 table has ${#tbl[@]} rows (58)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 40 ───────────────────────────────────────────────────────────────
plan40() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan40 smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN40 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./loopdiag_parse.py plan40)
    [ "${#tbl[@]}" -eq 108 ] || { echo "ABORT-PLAN40 table has ${#tbl[@]} rows (108)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 38 ───────────────────────────────────────────────────────────────
plan38() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell store arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN38 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan)
    [ "${#tbl[@]}" -eq 96 ] || { echo "ABORT-PLAN38 table has ${#tbl[@]} rows (96)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 41 ───────────────────────────────────────────────────────────────
plan41() { # smoke -> the whole plan (0), or the three smoke rows (1)
  local -a tbl
  local line cell store arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan41 smoke)
    [ "${#tbl[@]}" -eq 3 ] || { echo "ABORT-PLAN41 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan41)
    [ "${#tbl[@]}" -eq 108 ] || { echo "ABORT-PLAN41 table has ${#tbl[@]} rows (108)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 41b ──────────────────────────────────────────────────────────────
plan41b() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell store arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan41b smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN41B smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan41b)
    [ "${#tbl[@]}" -eq 48 ] || { echo "ABORT-PLAN41B table has ${#tbl[@]} rows (48)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 6 groups $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=6
  fi
}

# ── plan 41c ──────────────────────────────────────────────────────────────
plan41c() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell store arm seed rep n=0 b1g=0
  if [ -n "${LD_REPL_FILE:-}" ]; then
    # The replacement run (status 47): the slots voided by a witness are re-run ONCE, each with its own (cell, arm, seed, rep); at most 4.
    mapfile -t tbl < "$LD_REPL_FILE"
    { [ "${#tbl[@]}" -ge 1 ] && [ "${#tbl[@]}" -le 4 ]; } || { echo "ABORT-PLAN41C replacement list has ${#tbl[@]} rows (1 to 4)" >> "$OUT"; exit 3; }
  elif [ "$1" = "1" ]; then
    if [ -n "$W69" ]; then mapfile -t tbl < <(python3 ./plan69.py plan 41d "$W69" smoke)      # plan 69: a BASE and a CAND row on each of c1s, c1d, c2, c8 (G2: c2 only), section 17.7 item 6
    else mapfile -t tbl < <(if [ "$PLAN" = "41d" ]; then python3 ./place38_parse.py plan41d smoke; else python3 ./place38_parse.py plan41c smoke; fi); fi        # plan 41d adds a 600 MB c8 row
    [ "${#tbl[@]}" -eq "$([ -n "$W69" ] && python3 ./plan69.py count 41d "$W69" smoke || { [ "$PLAN" = "41d" ] && echo 3 || echo 2; })" ] || { echo "ABORT-PLAN41C smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    if [ "$W69" = "g3" ]; then      # plan 69c G3: plan 41d's 96 slots with the 24 reported Z slots interleaved (plan69.py g_table: section 3), 120 lines
      mapfile -t tbl < <(python3 ./plan69.py plan 41d g3)
      [ "${#tbl[@]}" -eq "$(python3 ./plan69.py count 41d g3)" ] || { echo "ABORT-PLAN41C table has ${#tbl[@]} rows (plan69.py count disagrees)" >> "$OUT"; exit 3; }
    else
    mapfile -t tbl < <(if [ "$PLAN" = "41d" ]; then python3 ./place38_parse.py plan41d; else python3 ./place38_parse.py plan41c; fi)
    [ "${#tbl[@]}" -eq 96 ] || { echo "ABORT-PLAN41C table has ${#tbl[@]} rows (96)" >> "$OUT"; exit 3; }
    fi
  fi
  # Plan 67 stage G (LD_WITNESS67 = g1 | g2, registration 5.2): after block 1 (s67_score.G_BLOCK1_N = 8 rows: plan 41c's first group, the smallest prefix that holds every (cell, arm) once) each (cell, arm)'s first row must be LIVE
  # with its G witnesses, else the stage stops (exit 6: FAILED-<stage>, the envelope goes on to the next stage). Not on the smoke, not on the replacement run.
  [ -z "$W67" ] || [ "$1" = "1" ] || [ -n "${LD_REPL_FILE:-}" ] || b1g="$(python3 -c 'import s67_score; print(s67_score.G_BLOCK1_N)')"
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
    n=$(( n + 1 ))
    # plan 69 (section 17.4): a stop (fs_over > 0, a G row still without gate=on after its replacement) is a LABEL, never a halt: the table runs to its end and the scorer prints the stops (s69_score.stop_rows)
    if [ -n "$W67" ] && [ "$b1g" -gt 0 ] && [ "$n" -eq "$b1g" ]; then
      if ! python3 ./s67_score.py block1g "$W67" "$OUT" >> "$OUT" 2>&1; then
        echo "FAILED-STAGE67 plan 41d ($W67) after block 1 ($n rows): a (cell, arm)'s first real row is not LIVE with its G witnesses; the stage stops $(date -u +%FT%TZ)" >> "$OUT"
        _lb_say "FAILED-STAGE67 plan 41d ($W67) -- stage stopped (block-1 rule)"; exit 6
      fi
      echo "BLOCK1-OK67 plan 41d ($W67) ($n rows)" >> "$OUT"
    fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 12 groups $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=12
  fi
}

if [ "$PLAN" = "41c" ] || [ "$PLAN" = "41d" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan41c 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan41c 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 48 (status 48b): plan 41c's 96 rows at section 48's sizes, cells c2, c1s, c8, c1d; smoke = CAND then BASE at c8 ──────────────────────
plan48() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ -n "${LD_REPL_FILE:-}" ]; then
    mapfile -t tbl < "$LD_REPL_FILE"
    { [ "${#tbl[@]}" -ge 1 ] && [ "${#tbl[@]}" -le 4 ]; } || { echo "ABORT-PLAN48 replacement list has ${#tbl[@]} rows (1 to 4)" >> "$OUT"; exit 3; }
  elif [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan48 smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN48 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan48)
    [ "${#tbl[@]}" -eq 96 ] || { echo "ABORT-PLAN48 table has ${#tbl[@]} rows (96)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 12 groups $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=12
  fi
}

if [ "$PLAN" = "48" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan48 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan48 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 52 (status 52): the reported block, 30 rows (6 groups x 5 arms) at c8-100, 600 MB; smoke = W0, W05, WDER (one row each, unscored) ──────────────
plan52() { # smoke -> the whole plan (0), or the three smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan52 smoke)
    [ "${#tbl[@]}" -eq 3 ] || { echo "ABORT-PLAN52 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan52)
    [ "${#tbl[@]}" -eq 30 ] || { echo "ABORT-PLAN52 table has ${#tbl[@]} rows (30)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 6 groups $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=6
  fi
}

if [ "$PLAN" = "52" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan52 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan52 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 53 (status 53): 60 rows, two blocks (c8-100 600 MB: 6 groups x 5 arms; c1d-400 5 GB: 12 groups of BASE, CAND and, in six, CANDS); smoke = one row of each arm per block (8) ──
plan53() { # smoke -> the whole plan (0), or the eight smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan53 smoke)
    [ "${#tbl[@]}" -eq 8 ] || { echo "ABORT-PLAN53 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan53)
    [ "${#tbl[@]}" -eq 60 ] || { echo "ABORT-PLAN53 table has ${#tbl[@]} rows (60)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 60 rows $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=2
  fi
}

if [ "$PLAN" = "53" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan53 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan53 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 54b (status 54, the store-budget block): 36 rows, c8-100 at 600 MB, six groups x six arms rotated; smoke = one row per arm (6) ──
plan54b() { # smoke -> the whole plan (0), or the six smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan54b smoke)
    [ "${#tbl[@]}" -eq 6 ] || { echo "ABORT-PLAN54B smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan54b)
    [ "${#tbl[@]}" -eq 36 ] || { echo "ABORT-PLAN54B table has ${#tbl[@]} rows (36)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE 36 rows $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$PLAN" = "54b" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan54b 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan54b 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 56 (status 56, the store-pool sweep): 70 rows = c8-100 (6 pools x 4) -> c2-100 (6 x 3) -> c1s-400 (2048 and 512 x 9, 1024 / 768 / 384 x 3) -> the c8 RWM_SUCC_DUMP row; smoke = 4 ──
# A slot whose pool echo is VOID, or whose dump row wrote under 100 000 records, is re-run ONCE (place38_parse.replace56 decides from the ledger); the replacement is a second row of the same slot.
run_slot56() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./place38_parse.py replace56 "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE56 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan56() { # smoke -> the whole plan (0), or the four smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan56 smoke)
    [ "${#tbl[@]}" -eq 4 ] || { echo "ABORT-PLAN56 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan56)
    [ "${#tbl[@]}" -eq 70 ] || { echo "ABORT-PLAN56 table has ${#tbl[@]} rows (70)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot56 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$PLAN" = "56" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan56 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan56 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plans 57a / 57b (status 57a, the emission-burst block at c1s: 63 rows; status 57b, the c1d pool sweep: 30 rows); smoke = 1 / 2 rows ──
# A slot whose pool or burst echo is VOID is re-run ONCE (place38_parse.replace57 decides from the ledger); the replacement is a second row of the same slot.
run_slot57() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./place38_parse.py replace57 "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE57 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan57() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py "plan$PLAN" smoke)
    if [ "$PLAN" = "57a" ]; then
      [ "${#tbl[@]}" -eq 1 ] || { echo "ABORT-PLAN57A smoke table has ${#tbl[@]} rows (1)" >> "$OUT"; exit 3; }
    else
      [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN57B smoke table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
    fi
  else
    mapfile -t tbl < <(python3 ./place38_parse.py "plan$PLAN")
    if [ "$PLAN" = "57a" ]; then
      [ "${#tbl[@]}" -eq 63 ] || { echo "ABORT-PLAN57A table has ${#tbl[@]} rows (63)" >> "$OUT"; exit 3; }
    else
      [ "${#tbl[@]}" -eq 30 ] || { echo "ABORT-PLAN57B table has ${#tbl[@]} rows (30)" >> "$OUT"; exit 3; }
    fi
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot57 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P57" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan57 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan57 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 59 (status 59, the evicting-seat m-bar readout): 5 slots of the one arm at c2-100 (seeds 42 / 7 / 42 / 7 / 42); smoke = 1 row ──
# A slot whose evicting-seat liveness witnesses fail is VOID and re-run ONCE (place38_parse.replace59 decides from the ledger); the replacement is a second row of the same slot.
run_slot59() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./place38_parse.py replace59 "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE59 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan59() { # smoke -> the whole plan (0), or the smoke row (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place38_parse.py plan59 smoke)
    [ "${#tbl[@]}" -eq 1 ] || { echo "ABORT-PLAN59 smoke table has ${#tbl[@]} rows (1)" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place38_parse.py plan59)
    [ "${#tbl[@]}" -eq 5 ] || { echo "ABORT-PLAN59 table has ${#tbl[@]} rows (5)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot59 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

# ── plan 64, stage R (status 64): 24 rows (12 RB + 12 RC, plan 41c's interleave); smoke = RB s42, RC s42 ──
# A slot voided by a non-F2 cause (an echo / rho / seat witness, a cotenant, a crash) is re-run ONCE and at most 2 slots are (plan64.py replace decides from the ledger); an F2 failure or a dead BASE warm-up never is.
run_slot64() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan64.py replace "$OUT" "$1" "$2" "$3" "$4" "$PLAN")"; then
    echo "REPLACE64 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the void row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan64() { # smoke -> the whole plan (0), or the two smoke rows (1); plan 65: 48 rows, and a smoke whose third row (RB s7 r1) runs only if RB s42 r1 died
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan64.py plan smoke "$PLAN")
    if [ "$P65" = 1 ]; then
      [ "${#tbl[@]}" -eq 3 ] || { echo "ABORT-PLAN65 smoke table has ${#tbl[@]} rows (3: the third is conditional)" >> "$OUT"; exit 3; }
    else
      [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN64 smoke table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
    fi
  else
    mapfile -t tbl < <(python3 ./plan64.py plan "$PLAN")
    if [ "$P65" = 1 ]; then
      [ "${#tbl[@]}" -eq 48 ] || { echo "ABORT-PLAN65 table has ${#tbl[@]} rows (48)" >> "$OUT"; exit 3; }
    else
      [ "${#tbl[@]}" -eq 24 ] || { echo "ABORT-PLAN64 table has ${#tbl[@]} rows (24)" >> "$OUT"; exit 3; }
    fi
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then
      # plan 65's conditional third smoke row: RB s7 r1 runs only when the ledger so far holds RB s42 r1 as BASE-F2-DEAD (registration 6); the dead row itself is never re-run
      if [ "$P65" = 1 ] && [ "$arm" = "RB" ] && [ "$seed" = "7" ] && ! python3 ./plan64.py cond65 "$OUT"; then continue; fi
      run_one "$cell" "$arm" "$seed" "$rep" "$store"
    else run_slot64 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

# ── plan 67 (status 67, VM batch 1): one stage per battery launch (LD_PLAN = 67a | 67r | 67p | 67o | 67d); the table, the row specs and the replacement cap are plan67.py's ──
# A slot voided by a PRECONDITION witness (a gauge print, pslot, the pool echo, rho, a twin without an account line) is re-run ONCE (plan67.py replace decides from the ledger); an S06-FAIL row never is. The block-1 rule
# (registration 5.2): after the stage's first block the arms' first real rows must be LIVE with their witnesses, else the stage stops with FAILED-STAGE67 (exit 6) and the envelope goes on to the next stage.
run_slot67() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan67.py replace "$PLAN" "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE67 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the void row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan67() { # smoke -> the whole table (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep n=0 b1
  if [ "$1" = "1" ]; then mapfile -t tbl < <(python3 ./plan67.py plan "$PLAN" smoke); else mapfile -t tbl < <(python3 ./plan67.py plan "$PLAN"); fi
  [ "${#tbl[@]}" -gt 0 ] && [ "${#tbl[@]}" -eq "$(python3 ./plan67.py count "$PLAN" $([ "$1" = "1" ] && echo smoke))" ] || { echo "ABORT-PLAN67 table has ${#tbl[@]} rows (plan67.py count disagrees)" >> "$OUT"; exit 3; }
  b1="$(python3 ./plan67.py block1n "$PLAN")"
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot67 "$cell" "$arm" "$seed" "$rep" "$store"; fi
    n=$(( n + 1 ))
    if [ "$1" != "1" ] && [ "$b1" -gt 0 ] && [ "$n" -eq "$b1" ]; then
      if ! python3 ./s67_score.py block1 "$PLAN" "$OUT" >> "$OUT" 2>&1; then
        echo "FAILED-STAGE67 plan $PLAN after block 1 ($n rows): an arm's first real row is not LIVE with its precondition witnesses; the stage stops $(date -u +%FT%TZ)" >> "$OUT"
        _lb_say "FAILED-STAGE67 plan $PLAN -- stage stopped (block-1 rule)"; exit 6
      fi
      echo "BLOCK1-OK67 plan $PLAN ($n rows)" >> "$OUT"
    fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}
# ── leg-rejoin guard: one stage per battery launch (LD_PLAN = rjR | rjO2 | rjO2s | rjO1s | rjO1h | rjO1v); the table, the row specs and the replacement cap are plan_rejoin.py's ──
# A slot voided (VOID-SHA / HARNESS / SHORT / STALL / NO-OUTAGE) is re-run ONCE (plan_rejoin.py replace decides from the ledger: at most MAX_REPLACED slots per stage); the void row stays in the ledger.
run_slotrj() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 "$RJPY" replace "$PLAN" "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE-RJ $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11: the void row's a1 stays as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
slots_installrj() { # group: a FRESH copy of every arm's seat binary at <slot root>/slot-<j>/raptorpath (j = `plan_rejoin.py slots`), each sha-checked against its seat's pin, before the group's first row
  local arm j seat bv sv dst
  while read -r arm j; do
    seat="$(python3 "$RJPY" seat "$arm")" || { _lb_say "ABORT-SLOT plan $PLAN group $1: no seat for arm $arm"; exit 5; }
    bv="LD_BIN_$seat"; sv="LD_SHA_$seat"; dst="${LD_SLOT_ROOT:?LD_SLOT_ROOT}/slot-$j/raptorpath"
    sudo -n mkdir -p "$LD_SLOT_ROOT/slot-$j" && sudo -n chmod 1777 "$LD_SLOT_ROOT" "$LD_SLOT_ROOT/slot-$j" && sudo -n install -m 0755 -o root -g root "${!bv}" "$dst" || { _lb_say "ABORT-SLOT plan $PLAN group $1: cannot install $arm's $seat binary at $dst"; exit 5; }
    [ "$(sha256sum "$dst" | cut -d' ' -f1)" = "${!sv}" ] || { _lb_say "ABORT-SHA plan $PLAN group $1: the slot copy $dst does not hash to seat $seat's pin ${!sv}"; exit 5; }
  done < <(python3 "$RJPY" slots "$PLAN" "$1")
  echo "SLOTS group=$1 $(python3 "$RJPY" slots "$PLAN" "$1" | tr '\n' ' ')$(date -u +%T)" >> "$OUT"
}
planrj() { # smoke -> the whole table (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep grp prevgrp=""
  if [ "$1" = "1" ]; then mapfile -t tbl < <(python3 "$RJPY" plan "$PLAN" smoke); else mapfile -t tbl < <(python3 "$RJPY" plan "$PLAN"); fi
  [ "${#tbl[@]}" -gt 0 ] && [ "${#tbl[@]}" -eq "$(python3 "$RJPY" count "$PLAN" $([ "$1" = "1" ] && echo smoke))" ] || { echo "ABORT-PLANRJ table has ${#tbl[@]} rows (plan_rejoin.py count disagrees)" >> "$OUT"; exit 3; }
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep grp <<< "$line"
    ROWGRP="$grp"      # a sixth column (the group) is the randomised order: install the group's slots at its first row, run from them
    if [ -n "$grp" ] && [ "$grp" != "$prevgrp" ]; then slots_installrj "$grp"; prevgrp="$grp"; fi
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slotrj "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  ROWGRP=""
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}
if [ "$PRJ" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    planrj 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  planrj 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^RJROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi
if [ "$P67" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan67 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan67 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P67ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 69 (stages K / A / RT / L / P of session 69b; reported only): one stage per battery launch (LD_PLAN = 69bk | 69ba | 69brt | 69bl | 69bp); the table, the row specs and the replacement cap are plan69.py's ──
run_slot69() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 "$P69PY" replace "$PLAN" "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE69 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the void row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
slots_install() { # group: a FRESH copy of every arm's seat binary at <slot root>/slot-<j>/raptorpath (j = `$P69PY slots`), each sha-checked against its seat's pin, before the group's first row
  local arm j seat bv sv dst
  while read -r arm j; do
    seat="$(python3 "$P69PY" seat "$PLAN" "$arm")" || { _lb_say "ABORT-SLOT plan $PLAN group $1: no seat for arm $arm"; exit 5; }
    bv="LD_BIN_$seat"; sv="LD_SHA_$seat"; dst="${LD_SLOT_ROOT:?LD_SLOT_ROOT}/slot-$j/raptorpath"
    sudo -n mkdir -p "$LD_SLOT_ROOT/slot-$j" && sudo -n chmod 1777 "$LD_SLOT_ROOT" "$LD_SLOT_ROOT/slot-$j" && sudo -n install -m 0755 -o root -g root "${!bv}" "$dst" || { _lb_say "ABORT-SLOT plan $PLAN group $1: cannot install $arm's $seat binary at $dst"; exit 5; }
    [ "$(sha256sum "$dst" | cut -d' ' -f1)" = "${!sv}" ] || { _lb_say "ABORT-SHA plan $PLAN group $1: the slot copy $dst does not hash to seat $seat's pin ${!sv}"; exit 5; }
  done < <(python3 "$P69PY" slots "$PLAN" "$1")
  echo "SLOTS group=$1 $(python3 "$P69PY" slots "$PLAN" "$1" | tr '\n' ' ')$(date -u +%T)" >> "$OUT"
}
plan69() { # smoke -> the whole table (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep grp prevgrp="" n=0
  if [ "$1" = "1" ]; then mapfile -t tbl < <(python3 "$P69PY" plan "$PLAN" smoke); else mapfile -t tbl < <(python3 "$P69PY" plan "$PLAN"); fi
  [ "${#tbl[@]}" -gt 0 ] && [ "${#tbl[@]}" -eq "$(python3 "$P69PY" count "$PLAN" $([ "$1" = "1" ] && echo smoke))" ] || { echo "ABORT-PLAN69 table has ${#tbl[@]} rows (plan69.py count disagrees)" >> "$OUT"; exit 3; }
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep grp <<< "$line"
    ROWGRP="$grp"      # a sixth column (the group) is the randomised order: install the group's slots at its first row, run from them
    if [ -n "$grp" ] && [ "$grp" != "$prevgrp" ]; then slots_install "$grp"; prevgrp="$grp"; fi
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot69 "$cell" "$arm" "$seed" "$rep" "$store"; fi
    n=$(( n + 1 ))
  done
  ROWGRP=""
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}
if [ "$P69" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan69 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan69 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P69ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$P64" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan64 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan64 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "59" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan59 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan59 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plans 60a / 60b (status 60, the store law's gauge session): the tables are plan60.py's (96 slots in 60a, 40 in 60b; smoke 2 rows; LD_REHEARSE=1 on 60a: the 10 rehearsal rows) ──
# A slot whose RWM_SLAW / RWM_DIAG / pool / evicting-seat witness is VOID is re-run ONCE, and so is a floor-pool DNF (s60 section 2; plan60.py replace decides from the ledger; a wrong binary never is); the replacement is a second row of the same slot.
run_slot60() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan60.py replace "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE60 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan60() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want
  if [ "$1" = "1" ]; then
    if [ "$PLAN" = "60a" ] && [ "${LD_REHEARSE:-0}" = "1" ]; then
      mapfile -t tbl < <(python3 ./plan60.py plan 60r)
      [ "${#tbl[@]}" -eq 10 ] || { echo "ABORT-PLAN60 rehearsal table has ${#tbl[@]} rows (10)" >> "$OUT"; exit 3; }
    elif [ "$PLAN" = "60b" ] && [ "${LD_REHEARSE:-0}" = "1" ]; then
      mapfile -t tbl < <(python3 ./plan60.py plan 60br)      # 60b's rehearsal: its 2-row smoke only (no evicting row since status 60 Amendment 2)
      [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN60 60b rehearsal table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
    else
      mapfile -t tbl < <(python3 ./plan60.py plan "$PLAN" smoke)
      [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN60 smoke table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
    fi
  else
    mapfile -t tbl < <(python3 ./plan60.py plan "$PLAN")
    want=96; [ "$PLAN" = "60b" ] && want=40
    # LD_NOGO (the rehearsal's NO-GO decisions, section 5) changes the table by rule (plan60.py), so the registered count is asserted only without it.
    [ -n "${LD_NOGO:-}" ] || [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN60 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
    [ "${#tbl[@]}" -gt 0 ] || { echo "ABORT-PLAN60 empty table" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot60 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P60" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan60 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan60 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 70a (status 70): c8-100, 36 rows; the table is plan70.py's; smoke = 2 rows, LD_REHEARSE=1: the 4 rehearsal rows ──
# A group starts only with rows x 165 s left to LD_HARD (plan70.py groupok); otherwise TRUNCATED-70a is written (a named sentinel, not a failure) and the session stops cleanly. A VOID row (witness, rc, DNF,
# leg drop, cotenant) is re-run ONCE at the END, in its own (arm, seed, rep) slot (plan70.py voided), as a second row of the slot (ATTEMPT_OFF=10 keeps the VOID row's logs); a wrong binary is never replaced (it aborts in run_one).
stage70() { # -> 0 whole, 3 truncated
  local per i=0 g=0 ng left line cell store arm seed rep why
  local -a tbl vd
  per="$(python3 ./plan70.py grouprows)"
  mapfile -t tbl < <(python3 ./plan70.py plan 70a)
  [ "${#tbl[@]}" -eq 36 ] || { echo "ABORT-PLAN70 table has ${#tbl[@]} rows (36)" >> "$OUT"; exit 3; }
  ng=$(( ${#tbl[@]} / per ))
  for line in "${tbl[@]}"; do
    if [ $(( i % per )) -eq 0 ]; then
      if [ -n "${LD_HARD:-}" ]; then
        left=$(( LD_HARD - $(date +%s) ))
        if ! python3 ./plan70.py groupok "$per" "$left"; then
          echo "TRUNCATED-70a groups=$g/$ng left=${left}s need=$(( per * 165 ))s (the next group is not started; not a failure) $(date -u +%FT%TZ)" >> "$OUT"
          touch "$OUTDIR/TRUNCATED-70a"
          break
        fi
      fi
      g=$(( g + 1 ))
    fi
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
    i=$(( i + 1 ))
  done
  [ -n "$(grep -a "^TRUNCATED-70a " "$OUT" 2>/dev/null)" ] || echo "STAGE70-COMPLETE rows=$i $(date -u +%FT%TZ)" >> "$OUT"
  mapfile -t vd < <(python3 ./plan70.py voided "$OUT")
  for line in "${vd[@]}"; do
    [ -n "$line" ] || continue
    read -r cell store arm seed rep why <<< "$line"
    left=$(( ${LD_HARD:-9999999999} - $(date +%s) ))
    if ! python3 ./plan70.py groupok 1 "$left"; then echo "REPLACE70-SKIPPED $cell $arm s$seed rep=$rep reason=$why: ${left}s left, a row needs 165 s" >> "$OUT"; continue; fi
    echo "REPLACE70 $cell $arm s$seed rep=$rep reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
    ATTEMPT_OFF=0
  done
  [ "$i" -lt "${#tbl[@]}" ] && return 3
  return 0
}
plan70() { # smoke -> the whole plan (0), or the smoke / rehearsal rows (1)
  local -a tbl
  local line cell store arm seed rep
  if [ "$1" = "1" ]; then
    if [ "${LD_REHEARSE:-0}" = "1" ]; then
      mapfile -t tbl < <(python3 ./plan70.py plan 70r)
      [ "${#tbl[@]}" -eq 4 ] || { echo "ABORT-PLAN70 rehearsal table has ${#tbl[@]} rows (4)" >> "$OUT"; exit 3; }
    else
      mapfile -t tbl < <(python3 ./plan70.py plan 70a smoke)
      [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN70 smoke table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
    fi
    for line in "${tbl[@]}"; do
      read -r cell store arm seed rep <<< "$line"
      run_one "$cell" "$arm" "$seed" "$rep" "$store"
    done
    return 0
  fi
  stage70 || true
  BLOCK=1
}

if [ "$P70" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan70 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan70 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plans 61a / 61b (status 61, the c3 sweep): the tables are plan61.py's (61a: 66 slots at c3-25 from LD_KNEE61, 61b: 30 at c2-100; smoke 1 row; LD_REHEARSE=1 on 61a: the 6 rehearsal rows R1-R6) ──
# A slot whose RWM_SLAW / RWM_DIAG / pool echo is VOID is re-run ONCE, and so is a c3 floor-pool DNF (and a pilot-row DNF in the rehearsal); plan61.py replace decides from the ledger; a wrong binary never is.
run_slot61() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan61.py replace "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE61 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan61() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want
  if [ "$PLAN" = "61a" ] && [ "${LD_REHEARSE:-0}" != "1" ]; then
    # 61a needs the rehearsal's pilot knee (LD_KNEE61, validated by plan61.py: numeric, inside [64, 192]); without it nothing is run.
    python3 ./plan61.py plan 61a smoke > /dev/null 2>&1 || { echo "ABORT-PILOT LD_KNEE61='${LD_KNEE61:-}' is unset or invalid: 61a needs the rehearsal's PILOT61 W-hat; NOTHING WAS RUN" >> "$OUT"; exit 3; }
  fi
  if [ "$1" = "1" ]; then
    if [ "$PLAN" = "61a" ] && [ "${LD_REHEARSE:-0}" = "1" ]; then
      mapfile -t tbl < <(python3 ./plan61.py plan 61r)
      [ "${#tbl[@]}" -eq 6 ] || { echo "ABORT-PLAN61 rehearsal table has ${#tbl[@]} rows (6)" >> "$OUT"; exit 3; }
    else
      mapfile -t tbl < <(python3 ./plan61.py plan "$PLAN" smoke)
      [ "${#tbl[@]}" -eq 1 ] || { echo "ABORT-PLAN61 smoke table has ${#tbl[@]} rows (1)" >> "$OUT"; exit 3; }
    fi
  else
    mapfile -t tbl < <(python3 ./plan61.py plan "$PLAN")
    want=66; [ "$PLAN" = "61b" ] && want=30
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN61 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ] && [ "${LD_REHEARSE:-0}" != "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot61 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P61" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan61 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan61 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plans 62r0 / 62a (status 62, c3 at jitter 0): the tables are plan62.py's (62r0: the 7 rehearsal rows R1-R6 + D1 and, when the pilot's case is not proportional, ONE re-probe of R4 / R5; 62a: 44 slots from LD_KNEE62,
# smoke 1 row). The rehearsal IS plan 62r0 (run_all runs it as its smoke: no battery after it). A slot VOID by an echo witness (or a floor DNF; in the rehearsal a probe DNF) is re-run ONCE (plan62.py replace); a wrong
# binary never is; ABORT-NETEM (run_one's check after every row) stops the launch.
run_slot62() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan62.py replace "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE62 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan62() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want probes lo hi
  if [ "$PLAN" = "62a" ]; then
    # 62a needs the rehearsal's pilot knee (LD_KNEE62, validated by plan62.py: numeric, inside [48, 192]); without it nothing is run.
    python3 ./plan62.py plan 62a smoke > /dev/null 2>&1 || { echo "ABORT-PILOT LD_KNEE62='${LD_KNEE62:-}' is unset or invalid: 62a needs the rehearsal's PILOT62 W-hat; NOTHING WAS RUN" >> "$OUT"; exit 3; }
  fi
  if [ "$PLAN" = "62r0" ]; then
    mapfile -t tbl < <(python3 ./plan62.py plan 62r0)
    [ "${#tbl[@]}" -eq 7 ] || { echo "ABORT-PLAN62 rehearsal table has ${#tbl[@]} rows (7)" >> "$OUT"; exit 3; }
  elif [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan62.py plan 62a smoke)
    [ "${#tbl[@]}" -eq 1 ] || { echo "ABORT-PLAN62 smoke table has ${#tbl[@]} rows (1)" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./plan62.py plan 62a)
    want=44
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN62 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$PLAN" = "62a" ] && [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot62 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$PLAN" = "62r0" ] && probes="$(python3 ./s62_score.py reprobe "$OUT")"; then
    # Section 3.3: the pilot's case is not proportional and a re-probe is registered: R4 / R5 are re-run ONCE at the new probes (the same rule applies to them; a second non-proportional case is NO-GO-PILOT).
    read -r lo hi <<< "$probes"
    echo "REPROBE62 probes $lo / $hi $(date -u +%T)" >> "$OUT"
    for arm in "G$lo" "G$hi"; do run_slot62 c3j0-25 "$arm" 42 1 def; done
  fi
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P62" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan62 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan62 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 51e (status 51, block E): the evicting seat with the spare-clamp gauge, paced; the tables are plan51e.py's (12 slots; smoke 1 PM row; LD_REHEARSE=1: PL, PM, U, one each; + LD_ONLY=PL: the PL-only recheck row) ──
# A slot whose RWM_SLAW / RWM_DIAG / evicting-seat liveness / pacing (pace-*) / gauge (spc-*) witness is VOID is re-run ONCE (plan51e.py replace decides from the ledger); a wrong binary never is, and a DNF is a datum.
run_slot51e() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan51e.py replace "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE51E $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the replacement's per-row logs are a11 / a12: the VOID row's a1 / a2 stay as evidence
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan51e() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want
  if [ "$1" = "1" ]; then
    if [ "${LD_REHEARSE:-0}" = "1" ]; then
      mapfile -t tbl < <(python3 ./plan51e.py plan 51e rehearsal); want=3
    else
      mapfile -t tbl < <(python3 ./plan51e.py plan 51e smoke); want=1
    fi
    [ -n "${LD_ONLY:-}" ] || [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN51E smoke table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
    [ "${#tbl[@]}" -gt 0 ] || { echo "ABORT-PLAN51E empty smoke table" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./plan51e.py plan 51e)
    want=12; [ "$(python3 ./plan51e.py dropped)" = 1 ] && want=7      # PL dropped by amendment: the PM and U slots only
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN51E table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot51e "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P51E" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan51e 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan51e 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 63 (status 63, F2's first VM contact): 10 slots (CONTROL then CAND for each of PL s42, PM s42, U s42, PL s7, PM s7); smoke = the CAND PL s42 row, rehearsal = CONTROL PL s42 then CAND PL s42. Rows run once: nothing is replaced. ──
plan63() { # smoke -> the whole plan (0), or the smoke row (1)
  local -a tbl
  local line cell store arm seed rep want
  if [ "$1" = "1" ] && [ "${LD_REHEARSE:-0}" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan63.py plan 63 rehearsal)      # section 63: CONTROL PL s42 then CAND PL s42, both reported, never re-run
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN63 rehearsal table has ${#tbl[@]} rows (2)" >> "$OUT"; exit 3; }
  elif [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan63.py plan 63 smoke)
    [ "${#tbl[@]}" -eq 1 ] || { echo "ABORT-PLAN63 smoke table has ${#tbl[@]} rows (1)" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./plan63.py plan 63)
    want=10
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN63 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

# ── plan 68 (status 68, the hand-off gate's step 1): the executed table of plan68.py (the registered 54 slots minus the UNBUILT cells, 9 rows each); smoke = rehearsal = one row per arm on K2. Rows run as the table says; nothing is replaced ──
plan68() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan68.py plan "$PLAN" smoke)
    want=3; [ "$P68R" = 1 ] && want=6; [ "$P68S" = 1 ] && want=6; [ "$P68T" = 1 ] && want=6; [ "$P68U" = 1 ] && want=4; [ "$P68V" = 1 ] && want=3
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN68 smoke table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./plan68.py plan "$PLAN")
    want=$(( 54 - 9 * $(python3 ./plan68.py unbuilt "$PLAN" | wc -w) ))      # the registered 54 slots, 9 per UNBUILT cell
    if [ "$P68R" = 1 ]; then      # 68r: 36 rows (GATE and Q on K2 / K8 / A2: 18; B / R4 / GATE on LR and PC: 18), 9 per UNBUILT paced cell dropped
      want=36; unit=9; for _u68 in $(python3 ./plan68.py unbuilt "$PLAN"); do case "$_u68" in LR|PC) want=$(( want - unit )) ;; esac; done
    fi
    if [ "$P68S" = 1 ]; then      # 68s: 30 rows (GATE on K2 / K8 / A2: 9; B / R4 / GATE on BU: 9; B / R4 / GATE / twin on PH: 12), the rows of an UNBUILT cell dropped
      want=30; for _u68 in $(python3 ./plan68.py unbuilt "$PLAN"); do case "$_u68" in BU) want=$(( want - 9 )) ;; PH) want=$(( want - 12 )) ;; esac; done
    fi
    if [ "$P68T" = 1 ]; then      # 68t: 54 rows (GATE on K2 / K8 / A2: 9; B / R4 / GATE on BW at three frame sizes: 27; on P7 and P8: 18)
      want=54
    fi
    [ "$P68U" = 1 ] && want=36      # 68u: W1 / W2 / W4 x (BASE R4, BASE GATE, CAND R4, CAND GATE) x 3
    [ "$P68V" = 1 ] && want=27      # 68v: K2 / K8 / A2 x (GATE on BASE, GATE on CAND, the CAND twin) x 3
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN68 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}

if [ "$P68" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan68 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan68 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$P63" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan63 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan63 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 51 (status 51, block 51): one cell per launch (LD_CELL), 76 slots in six blocks; smoke / rehearsal = H-B, H-R, B+, N-A ──
# A slot whose delta / diag / batching / symbol-size / chi witness is VOID, or a completed row under 30 s of ticks (VOID-SHORT), is re-run ONCE (plan51.py replace); a block is started only with rows x 215 s left before LD_HARD.
run_slot51() { # cell arm seed rep store
  local why
  ATTEMPT_OFF=0
  run_one "$@"
  if why="$(python3 ./plan51.py replace "$OUT" "$1" "$2" "$3" "$4")"; then
    echo "REPLACE51 $1 $2 s$3 rep=$4 reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10
    run_one "$@"
    ATTEMPT_OFF=0
  fi
}
plan51() { # smoke -> the whole plan (0), or the smoke rows (1)
  local -a tbl
  local line cell store arm seed rep want prev="" rows left need b=0
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./plan51.py plan 51 smoke)
    [ "${#tbl[@]}" -eq 4 ] || { echo "ABORT-PLAN51 smoke table has ${#tbl[@]} rows (4)" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./plan51.py plan 51)
    want=76
    [ "${#tbl[@]}" -eq "$want" ] || { echo "ABORT-PLAN51 table has ${#tbl[@]} rows ($want)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ "$rep" != "$prev" ]; then
      [ -z "$prev" ] || { echo "BLOCK-COMPLETE rep=$prev $(date -u +%FT%TZ)" >> "$OUT"; b=$(( b + 1 )); }
      rows=$(printf '%s\n' "${tbl[@]}" | awk -v r="$rep" '$5==r' | wc -l)
      if [ -n "${LD_HARD:-}" ]; then
        left=$(( LD_HARD - $(date +%s) )); need=$(( rows * ${LD_BLOCK_ROW_S:-215} ))
        if [ "$left" -lt "$need" ]; then echo "ABORT-BUDGET block $rep: ${left}s before LD_HARD, need $need (rows $rows x ${LD_BLOCK_ROW_S:-215} s); battery stopped" >> "$OUT"; exit 6; fi
      fi
      prev="$rep"
    fi
    if [ "$1" = "1" ]; then run_one "$cell" "$arm" "$seed" "$rep" "$store"; else run_slot51 "$cell" "$arm" "$seed" "$rep" "$store"; fi
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$prev $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

if [ "$P51" = 1 ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan51 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan51 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 46 ───────────────────────────────────────────────────────────────
plan46() { # smoke -> the 22 battery rows (0), or the two check rows (1)
  local -a tbl
  local line cell store arm seed rep variant
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place46_parse.py plan smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN46 check-row table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place46_parse.py plan)
    [ "${#tbl[@]}" -eq 22 ] || { echo "ABORT-PLAN46 table has ${#tbl[@]} rows (22)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell store arm seed rep variant <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store" "$variant"
  done
  [ "$1" != "1" ] && { echo "BLOCK-COMPLETE 22 rows $(date -u +%FT%TZ)" >> "$OUT"; BLOCK=1; }
  return 0
}

if [ "$PLAN" = "46" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan46 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan46 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P46ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "41b" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan41b 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan41b 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

# ── plan 43 ───────────────────────────────────────────────────────────────
plan43() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place43_parse.py plan smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN43 smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place43_parse.py plan)
    [ "${#tbl[@]}" -eq 24 ] || { echo "ABORT-PLAN43 table has ${#tbl[@]} rows (24)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

# ── plan 43b ──────────────────────────────────────────────────────────────
plan43b() { # smoke -> the whole plan (0), or the two smoke rows (1)
  local -a tbl
  local line cell arm seed rep prev="" b=0 last_seed="" last_rep=""
  if [ "$1" = "1" ]; then
    mapfile -t tbl < <(python3 ./place43_parse.py plan43b smoke)
    [ "${#tbl[@]}" -eq 2 ] || { echo "ABORT-PLAN43B smoke table has ${#tbl[@]} rows" >> "$OUT"; exit 3; }
  else
    mapfile -t tbl < <(python3 ./place43_parse.py plan43b)
    [ "${#tbl[@]}" -eq 9 ] || { echo "ABORT-PLAN43B table has ${#tbl[@]} rows (9)" >> "$OUT"; exit 3; }
  fi
  for line in "${tbl[@]}"; do
    read -r cell arm seed rep <<< "$line"
    if [ "$1" != "1" ] && [ -n "$prev" ] && [ "$prev" != "$seed/$rep" ]; then
      echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
      b=$(( b + 1 ))
    fi
    prev="$seed/$rep"; last_seed="$seed"; last_rep="$rep"
    run_one "$cell" "$arm" "$seed" "$rep"
  done
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE rep=$last_rep seed=$last_seed block=$b $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=$(( b + 1 ))
  fi
}

if [ "$PLAN" = "43b" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan43b 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan43b 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P43ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "43" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan43 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan43 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P43ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "41" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan41 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan41 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "38" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan38 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan38 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^P38ROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "40" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan40 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan40 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "36" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan36 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan36 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "34" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan34 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan34 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "29" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan29 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan29 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "$PLAN" = "27" ]; then
  if [ "${LD_SMOKE:-0}" = "1" ]; then
    plan27 1
    echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
    exit 0
  fi
  plan27 0
  echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
  grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
  echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

if [ "${LD_SMOKE:-0}" = "1" ]; then
  run_one c1s-400 MAIN 42 1
  run_one c2-100 S192 42 1
  echo "LD-BATTERY-DONE tag=$TAG blocks=0 $(date -u +%FT%TZ)" >> "$OUT"
  exit 0
fi

GRID_C1S=(192 256 384 512 768 1024 1536 2048)
GRID_C2=(64 96 128 192 256 384 512 1024)
sweep() { # cell block seed rep n...   (ascending on even blocks, descending on odd)
  local cell="$1" b="$2" seed="$3" rep="$4" n i
  shift 4
  local grid=("$@")
  if [ $(( b % 2 )) -eq 0 ]; then
    for n in "${grid[@]}"; do run_one "$cell" "S$n" "$seed" "$rep"; done
  else
    for (( i=${#grid[@]}-1; i>=0; i-- )); do run_one "$cell" "S${grid[$i]}" "$seed" "$rep"; done
  fi
}

BLOCK=0
for SPEC in "42 1" "7 1" "42 2"; do
  read -r SEED REP <<< "$SPEC"
  run_one c1s-400 MAIN "$SEED" "$REP"
  run_one c2-100 MAIN "$SEED" "$REP"
  sweep c1s-400 "$BLOCK" "$SEED" "$REP" "${GRID_C1S[@]}"
  [ "$BLOCK" -lt 2 ] && sweep c2-100 "$BLOCK" "$SEED" "$REP" "${GRID_C2[@]}"
  echo "BLOCK-COMPLETE rep=$REP seed=$SEED block=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
  BLOCK=$(( BLOCK + 1 ))
done
echo "=== ARMCOUNTS $(date -u +%FT%TZ)" >> "$OUT"
grep -ac '^LDROW ' "$OUT" | sed 's/^/ROWS /' >> "$OUT"
echo "LD-BATTERY-DONE tag=$TAG blocks=$BLOCK $(date -u +%FT%TZ)" >> "$OUT"
exit 0
