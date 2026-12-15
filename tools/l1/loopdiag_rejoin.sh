#!/bin/bash
# Leg-rejoin guard (docs/derivations/rejoin-vm-guard-registration-2.md; plan_rejoin.py, s_rejoin.py, s_rejoin_r.py, s_rejoin_t.py, blackout_inject.py, RWM_BLACKOUT in perf_rwm_c.sh): the SESSION ENVELOPE of LD_PLAN = rejoin-3 (stage T, stage R, then the outage stages O2, O2s, O1s, O1v; stage T = tun_rj_battery.sh scored by s_rejoin_t.py: transfers on seats B and S and the mixed-version refusals; stage R = the Realtime goodput rows of loopdiag_battery.sh, scored by s_rejoin_r.py).
# SOURCED by loopdiag_run_all.sh (PRJ=1) after the locks, the launch precondition, the budget guard, the tools gates and the definitions of run_suites / reuse_prior_tools / tools_manifest; it never returns (every path exits).
# Shaped as loopdiag_p67.sh, with three seats instead of seven and no source trees: every binary is PREBUILT (nothing is built here, no engine suites run).
#
#   LD_PLAN=rejoin-3 LD_REHEARSE=1   the rehearsal: install the seats (shas RECORDED, or checked when LD_BIN_SHA_<SEAT> is given), the seat identity checks, the tools tests, and one smoke row per (stage, arm, cell). No scored row.
#                                    Ends LD-ALL-REHEARSAL-DONE with $RUN/AMENDMENT-REJOIN.txt and $RUN/BINSHA.txt for the registration (the shas, the budget, the draws).
#   LD_PLAN=rejoin-4                 registration 3 (docs/derivations/rejoin-vm-guard-registration-3.md): stage O1v alone, seats B and M, M scored under the owner's lines (run_all exports RJ_SESSION=rejoin-4; rehearsal as above)
#   LD_PLAN=rejoin-7                 the acceptor's DEAD close (rel-oneway-gap): stages O1s (6 Mbit/s) and O1h (40 Mbit/s), seats B = main and M = the candidate; run_all exports RJ_SESSION=rejoin-7; OWROW / OWSUM / OWPAIR
#   LD_PLAN=rejoin-5                 the rejoin-handshake rtt0 change (O1v alone, seats B = main (rejoins, prints [RJ]) and M = the candidate; run_all exports RJ_SESSION=rejoin-5; HSPRED beside the owner's lines)
#   LD_PLAN=rejoin-3                 the launch: stages T, R, O2, O2s, O1s, O1v in that order (plan_rejoin.py stages), each one battery (LD_PLAN = rjT | rjR | rjO2 | rjO2s | rjO1s | rjO1v), scored by s_rejoin.py, then the session lines (REJOINFINAL, TSENDFINAL, PROMOTION, MERGE-RULE).
# Seats (plan_rejoin.py): B = accbe909 (prints no `[RJ]`), M = rejoin-fix2 (`[RJ]` with cands / displaced, reported only), S = rejoin-fix3, the candidate (`[RJ]` and the T-send gauge); stage T runs B and S only. Binaries: LD_BIN_PREBUILT_<SEAT> (a path) and LD_BIN_SHA_<SEAT> (its sha) for every seat; a launch needs both and the REHEARSAL'S
# recorded sha (BINSHA.txt of LD_REHEARSAL_RUN, compared by plan_rejoin.py rehearsal-check: the registered sha is recorded there, so no tracked file changes between the rehearsal and the launch and the tools tests are
# reused, not re-run); plan_rejoin.py pin-sha stays empty (a test hook: a given sha is compared to it when non-empty); LD_TEST_SEAMS=1 (the stub marker) waives the rehearsal when no run dir is handed. The padded control X rides the core stages, not this session.
# Test seams (plan_rejoin.py seams: LD_HARD_MIN_S, LD_ROW_BYTES, LD_BLOCK_ROW_S, the N_* constants): run_all aborts ABORT-SEAM before the locks unless LD_TEST_SEAMS=1.
# Budget (plan_rejoin.py budget-report): a stage with under max(1800, its worst-case seconds + 600) before LD_HARD is not started (ABORT-BUDGET, NOT-STARTED, rc 8); a battery killed at LD_HARD reads TRUNCATED (rc 7), scored on the rows it has
# (every HOLDS reads NOT SHOWN). Neither is a failure: the session ends TRUNCATED-ALL (exit 7) unless another stage failed.
# Abort classes: ABORT-PREFLIGHT (a missing tool), ABORT-SEAT (a given sha is not the registered one, or an identity string fails), ABORT-BUILD (a missing prebuilt, a sha against its pin), ABORT-TESTS, ABORT-SMOKE, ABORT-BUDGET,
# ABORT-RJSEAM (the blackout seam did not execute: a smoke row without its on / off stamps or, on S, without the death, or the rehearsal's real-tc idle-namespace check failed; NOT the test-seam abort
# ABORT-SEAM of run_all, which keeps its meaning), ABORT-REHEARSAL-RJ (a launch needs the rehearsal's run dir, LD_REHEARSAL_RUN, with every stage's REHEARSAL-PASS), ABORT-SCORE (the scorer faulted: no stage label).
# Randomised order and slots: the plan table's sixth column is the group; the battery installs a fresh copy of each arm's seat binary into the group's slots (LD_SLOT_ROOT, plan_rejoin.py slots) before its first row.

RJ_SEATS=($(python3 ./plan_rejoin.py session-seats))
RJ_LEAD="${RJ_SEATS[-1]}"      # the session's scored candidate seat (rejoin-3: S, rejoin-4 and rejoin-5: M); the batteries install every seat by arm (LD_BIN_<seat>)
[ "$(python3 ./plan_rejoin.py session-name)" = "$PLAN" ] || fail_all "ABORT-PLAN plan $PLAN: plan_rejoin.py is set to session $(python3 ./plan_rejoin.py session-name) (RJ_SESSION=${RJ_SESSION:-unset}); NOTHING WAS RUN"
RJ_STAGES=($(python3 ./plan_rejoin.py stages "$PLAN"))
rj_have() { # tool
  if [ "${LD_TEST_SEAMS:-}" = 1 ]; then case " ${STUB_MISSING_TOOLS:-} " in *" $1 "*) return 1 ;; esac; return 0; fi
  command -v "$1" > /dev/null 2>&1
}
rj_tools() {
  local need=(python3 sha256sum awk sed tar timeout flock xargs find sort ip tc ping tcpdump) t miss=()
  for t in "${need[@]}"; do rj_have "$t" || miss+=("$t"); done
  [ "${#miss[@]}" = 0 ] || fail_all "ABORT-PREFLIGHT plan $PLAN step tools: missing ${miss[*]}; NOTHING WAS RUN"
}
rj_tools
# a launch needs the rehearsal that registered it: its run dir (LD_REHEARSAL_RUN) holding every stage's REHEARSAL-PASS, AMENDMENT-REJOIN.txt, BINSHA.txt (with the shas this launch was given). The stub marker
# LD_TEST_SEAMS=1 waives it unless the case asks for it (LD_REQUIRE_REHEARSAL=1) or hands a run dir.
if [ "$REHEARSE" != 1 ] && { [ "${LD_TEST_SEAMS:-}" != 1 ] || [ "${LD_REQUIRE_REHEARSAL:-}" = 1 ] || [ -n "${LD_REHEARSAL_RUN:-}" ]; }; then
  _rr="$(python3 ./plan_rejoin.py rehearsal-check "${LD_REHEARSAL_RUN:-}" "$PLAN")" || fail_all "ABORT-REHEARSAL-RJ plan $PLAN: ${_rr#ABORT-REHEARSAL-RJ }; NOTHING WAS RUN"
fi
era "LD-ALL plan $PLAN seats: ${RJ_SEATS[*]} stages: ${RJ_STAGES[*]} (rehearsal=$REHEARSE)"

# ── 1. the binaries: prebuilt, installed onto the root-owned tmpfs tree (equal-length paths), sha-checked against the given pin and the registered one ──
sudo -n mkdir -p "$SHM" "$RUN" && sudo -n chmod 1777 "$SHM" "$RUN" || fail_all "ABORT-SHM cannot create the root-owned tmpfs tree"
declare -A RJBIN RJSHA
mkdir -p "$RUN/binsrj"
T0=$(date +%s)
: > "$RUN/BINSHA.txt"
for _s in "${RJ_SEATS[@]}"; do
  _pre="LD_BIN_PREBUILT_$_s"; _pin="LD_BIN_SHA_$_s"
  _out="$SHM/bin-$_s/raptorpath"
  _reg="$(python3 ./plan_rejoin.py pin-sha "$_s")"
  sudo -n mkdir -p "$SHM/bin-$_s" && sudo -n chmod 1777 "$SHM/bin-$_s" || fail_all "ABORT-SHM cannot create $SHM/bin-$_s"
  [ -n "${!_pre:-}" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre is unset (both seats are prebuilt; nothing is built here); NOTHING WAS RUN"
  [ -f "${!_pre}" ] && [ -x "${!_pre}" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre=${!_pre} is not an executable file; NOTHING WAS RUN"
  if [ "$REHEARSE" != 1 ]; then
    [ -n "${!_pin:-}" ] || fail_all "ABORT-BUILD plan $PLAN: $_pre needs $_pin (the registration's pin); NOTHING WAS RUN"
    # the registered sha is the rehearsal's (BINSHA.txt, compared above by rehearsal-check with the given $_pin); an unregistered launch has no LD_REHEARSAL_RUN and aborted there (ABORT-REHEARSAL-RJ)
  fi
  [ -z "$_reg" ] || [ -z "${!_pin:-}" ] || [ "$_reg" = "${!_pin}" ] || fail_all "ABORT-SEAT plan $PLAN seat $_s: $_pin ${!_pin} is not the registered sha $_reg; NOTHING WAS RUN"
  sudo -n install -m 0755 -o root -g root "${!_pre}" "$_out" || fail_all "ABORT-BUILD plan $PLAN seat $_s: copy"
  RJBIN[$_s]="$_out"; RJSHA[$_s]="$(sha256sum "$_out" | cut -d' ' -f1)"
  echo "${RJSHA[$_s]}  $_out  seat=$_s" >> "$RUN/BINSHA.txt"
  cp "${!_pre}" "$RUN/binsrj/$_s-raptorpath" || fail_all "ABORT-BUILD plan $PLAN: cannot keep $_s's binary in $RUN/binsrj"
  if [ -n "${!_pin:-}" ]; then
    [ "${RJSHA[$_s]}" = "${!_pin}" ] || fail_all "ABORT-BUILD plan $PLAN seat $_s: installed ${RJSHA[$_s]} != pinned $_pin ${!_pin}"
    era "LD-ALL seat $_s binary ${RJSHA[$_s]} equals its pin"
  else
    era "LD-ALL seat $_s binary ${RJSHA[$_s]} RECORDED (no $_pin: the rehearsal records it for the registration)"
  fi
done
era "LD-ALL seats installed wall=$(( $(date +%s) - T0 ))s"
for _a in "${RJ_SEATS[@]}"; do
  for _b in "${RJ_SEATS[@]}"; do
    [[ "$_a" < "$_b" ]] || continue
    [ "${RJSHA[$_a]}" != "${RJSHA[$_b]}" ] || fail_all "ABORT-BUILD plan $PLAN: the seats $_a and $_b are the same binary (${RJSHA[$_a]})"
    [ "${#RJBIN[$_a]}" = "${#RJBIN[$_b]}" ] || fail_all "ABORT-BUILD plan $PLAN: the seats' install paths differ in length (${RJBIN[$_a]} / ${RJBIN[$_b]})"
  done
done

# ── 2. the seat identity: the strings each binary must and must not hold (ABORT-SEAT, before any row, a rehearsal included): every seat carries the pacer, M and S the `[RJ]` readout (with displaced:), B none, only S the T-send gauge ──
for _s in "${RJ_SEATS[@]}"; do
  while read -r _kind _str; do
    case "$_kind" in
      need) grep -aqF -- "$_str" "${RJBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary has no '$_str' string: it is not the registered build; NOTHING WAS RUN" ;;
      forbid) ! grep -aqF -- "$_str" "${RJBIN[$_s]}" || fail_all "ABORT-SEAT plan $PLAN seat $_s: the binary carries '$_str': it is not the registered build; NOTHING WAS RUN" ;;
    esac
  done < <(python3 ./plan_rejoin.py strings "$_s")
done
era "LD-ALL seat identity strings hold for ${RJ_SEATS[*]}"

# ── 3. the tools tests (python and bash): a rehearsal always runs them and writes TOOLS-TESTS-OK + TOOLS-MANIFEST.sha256; a launch reuses them (LD_PRIOR_TOOLS) on a byte-identical tools/l1, else runs them ──
SD="$RUN/suites"; mkdir -p "$SD"
# a launch reuses the rehearsal's tools-test record (its run dir is LD_REHEARSAL_RUN) when tools/l1 is byte-identical to the rehearsal's tree: no tracked file changes between them (the registered shas live in BINSHA.txt, not in plan_rejoin.py), so the
# +600 s re-run never happens; LD_PRIOR_TOOLS overrides the default
[ "$REHEARSE" = 1 ] || [ -n "${LD_PRIOR_TOOLS:-}" ] || LD_PRIOR_TOOLS="${LD_REHEARSAL_RUN:-}"
ENGINE_SUITES=0; ENGINE_WHY="(plan $PLAN: no engine suites; both seats are prebuilt)"
if [ "$REHEARSE" != 1 ] && [ -n "${LD_PRIOR_TOOLS:-}" ] && reuse_prior_tools; then
  echo "ENGINE-SUITES-REUSED $ENGINE_WHY" > "$SD/TESTS.txt"; echo "TOOLS-TESTS-REUSED $PRIOR_TOOLS_DIR" >> "$SD/TESTS.txt"
else
  run_suites || fail_all "ABORT-TESTS ($SD/TESTS.txt)"
fi
era "LD-ALL tools tests ok"

# ── 3b. the rehearsal's real-tc idle-namespace check (registration section 8): the injector against the REAL tc once, a one-second blackout on an idle namespace pair: the part the stub cannot cover (netns, tc).
# Stub mode skips it (no netns / tc there; LD_RJ_REALTC_STUB=fail makes the skip a failure so the abort path is exercised); on the VM a failure is ABORT-RJSEAM before any smoke row.
rj_realtc_check() {
  if [ "${LD_TEST_SEAMS:-}" = 1 ]; then
    [ "${LD_RJ_REALTC_STUB:-ok}" != fail ] || fail_all "ABORT-RJSEAM plan $PLAN: the real-tc idle-namespace check failed (stub: LD_RJ_REALTC_STUB=fail); NOTHING WAS MEASURED"
    era "LD-ALL real-tc idle-namespace check SKIPPED (stub mode: no netns / tc)"; touch "$RUN/REALTC-SKIPPED"; return 0
  fi
  local _pin=(); [ "$PLAN" != rejoin-5 ] || _pin=(--neigh-pin)      # rejoin-5: the check also shows the neighbour pin holding across the blackout on / off
  sudo -n python3 ./blackout_inject.py realtc-check --out "$RUN/REALTC.txt" "${_pin[@]}" > "$RUN/realtc-check.out" 2>&1 \
    || fail_all "ABORT-RJSEAM plan $PLAN: the real-tc idle-namespace check failed: $(tail -n 3 "$RUN/realtc-check.out" | tr '\n' ' '); NOTHING WAS MEASURED"
  era "LD-ALL real-tc idle-namespace check passed: $(head -c 200 "$RUN/REALTC.txt")"; touch "$RUN/REALTC-PASS"
}

# ── 4. one stage ──
# returns 0 = the stage ran to the end (its verdicts are in score.txt), 1 = it did not complete, 2 = the rehearsal's smoke passed, 6 = the block-1 rule (unused here), 7 = cut at LD_HARD (TRUNCATED), 8 = not started (ABORT-BUDGET).
stagerj() { # name
  local name="$1" bplan dir smk bto brc ok=0 T1 sbrc smrc smkto minst bat=loopdiag_battery.sh
  [ "$name" != t ] || bat=tun_rj_battery.sh      # stage T is its own battery (the tunnel, no outage table); the scorer dispatch is s_rejoin.py's (plan rjT -> s_rejoin_t.py)
  bplan="$(python3 ./plan_rejoin.py stage-plan "$name")"
  dir="$RUN/$(python3 ./plan_rejoin.py stage-dir "$name")"
  mkdir -p "$dir"
  local SENV=(LD_OUTDIR="$dir" LD_HARD="${LD_HARD:-}" LD_REHEARSE="$REHEARSE" LD_WITNESS54=0 LD_WITNESS64=0 LD_PLAN="$bplan" LD_SEATSRJ="$(python3 ./plan_rejoin.py stage-seats "$name")" LD_BIN="${RJBIN[$RJ_LEAD]}" LD_SHA="${RJSHA[$RJ_LEAD]}" RJ_SESSION="$RJ_SESSION" LD_SLOT_ROOT="$SHM/slots-$name")
  local _s
  for _s in "${RJ_SEATS[@]}"; do SENV+=("LD_BIN_$_s=${RJBIN[$_s]}" "LD_SHA_$_s=${RJSHA[$_s]}"); done
  SENV+=("LD_NEIGH_PIN=$([ "$PLAN" = rejoin-5 ] && echo 1 || echo 0)")      # rejoin-5 only: the leg's neighbour entries are pinned static and witnessed at the restore (blackout_inject.py --neigh-pin); rejoin-3 / rejoin-4 rows run as before
  [ "${LD_TEST_SEAMS:-}" != 1 ] || SENV+=(LD_TEST_SEAMS=1 LD_BLOCK_ROW_S="${LD_BLOCK_ROW_S:-}" LD_ROW_BYTES="${LD_ROW_BYTES:-}")      # the test seams reach a battery only under the explicit stub marker
  if [ "$REHEARSE" = 1 ]; then
    era "LD-ALL stage $name smoke; $(prec_samples | cut -d" " -f2-) io=$(grep '^full' "$PROCFS"/pressure/io)"
    # the smoke is bounded: min(smoke budget, the time left to LD_HARD); a timeout is ABORT-SMOKE with the reason (a hung smoke must not eat the session's budget)
    smkto=$(( LD_HARD - $(date +%s) )); [ "$smkto" -le 1800 ] || smkto=1800
    if [ "$smkto" -lt 1 ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: no time left before LD_HARD"; return 1; fi
    timeout "$smkto" sudo -n env "${SENV[@]}" LD_TAG=smoke LD_SMOKE=1 bash ./$bat
    sbrc=$?
    if [ "$sbrc" = "124" ]; then touch "$dir/ABORT-SMOKE"; era "ABORT-SMOKE stage $name: the smoke timed out after ${smkto}s"; return 1; fi
    python3 ./s_rejoin.py smoke "$bplan" "$dir/smoke.log" > "$dir/smoke-check.txt" 2>&1
    smrc=$?
    if [ "$sbrc" != "0" ] || [ "$smrc" != "0" ]; then
      cat "$dir/smoke-check.txt" 2>/dev/null; touch "$dir/ABORT-SMOKE"
      if grep -aq '^ABORT-RJSEAM' "$dir/smoke-check.txt" 2>/dev/null; then touch "$dir/ABORT-RJSEAM"; era "ABORT-RJSEAM stage $name: $(grep -a '^ABORT-RJSEAM' "$dir/smoke-check.txt" | head -1 | cut -c1-300)"; fi
      era "ABORT-SMOKE stage $name (smoke-check.txt)"; return 1
    fi
    cat "$dir/smoke-check.txt"; touch "$dir/SMOKE-PASS" "$dir/REHEARSAL-PASS"; era "LD-ALL stage $name SMOKE-PASS (rehearsal: smoke only, no battery)"
    return 2
  fi
  minst="$(python3 ./plan_rejoin.py min-stage "$name")"
  bto=$(( LD_HARD - $(date +%s) ))
  if [ "$bto" -lt "$minst" ]; then era "ABORT-BUDGET stage $name: ${bto}s left before LD_HARD (need $minst): not started"; touch "$dir/NOT-STARTED"; return 8; fi
  T1=$(date +%s)
  timeout "$bto" sudo -n env "${SENV[@]}" LD_TAG=ld bash ./$bat
  brc=$?
  era "LD-ALL stage $name battery rc=$brc wall=$(( $(date +%s) - T1 ))s"
  if [ "$brc" = "124" ]; then      # timeout's rc: the battery was killed at LD_HARD: the scorer reads the line and prints TRUNCATED / NOT SHOWN in place of HOLDS
    { echo; echo "LD-BATTERY-TRUNCATED at LD_HARD $(date +%s)"; } >> "$dir/ld.log"; touch "$dir/TRUNCATED"; era "TRUNCATED stage $name: the battery hit LD_HARD (LD-BATTERY-TRUNCATED in $dir/ld.log)"
  fi
  python3 ./s_rejoin.py score "$bplan" "$dir/ld.log" > "$dir/score.txt" 2>&1
  _src=$?
  if [ "$_src" != 0 ] || ! grep -aq '^REJOINSTAGE' "$dir/score.txt"; then      # a scorer fault is its own abort, never a label
    grep -aq '^ABORT-SCORE' "$dir/score.txt" || echo "ABORT-SCORE stage=$name plan=$bplan scorer rc=$_src without a REJOINSTAGE line" >> "$dir/score.txt"
    touch "$dir/ABORT-SCORE"; era "ABORT-SCORE stage $name: $(grep -a '^ABORT-SCORE' "$dir/score.txt" | head -1 | cut -c1-300)"; return 1
  fi
  python3 ./s_rejoin.py stops "$bplan" "$dir/ld.log" >> "$dir/score.txt" 2>&1
  if [ "$name" = t ]; then [ "$brc" = "0" ] && ok=1; else [ "$brc" = "0" ] && python3 ./plan_rejoin.py check "$bplan" "$dir/ld.log" && ok=1; fi      # T has no row table to check against; its completeness is TRJDONE, read by the scorer
  era "LD-ALL stage $name end ok=$ok $(grep -aE '^REJOINSTAGE' "$dir/score.txt" | head -1 | cut -c1-200)"
  [ -e "$dir/TRUNCATED" ] && return 7      # cut at LD_HARD: scored (never HOLDS), not a failure
  [ "$ok" = "1" ] && touch "$dir/DONE" && return 0
  return 1
}

# ── 5. the session ──
RJ_RC=(); RJ_BAD=(); RJ_CUT=()
if [ "$REHEARSE" = 1 ]; then
  rj_realtc_check
  for _st in "${RJ_STAGES[@]}"; do
    stagerj "$_st"; _rc=$?
    [ "$_rc" = "2" ] && continue
    fail_all "rehearsal: stage $_st smoke did not pass ($_st)"
  done
  {
    echo "AMENDMENT-REJOIN plan $PLAN rehearsal $(date -u +%FT%TZ)"
    for _s in "${RJ_SEATS[@]}"; do echo "BINSHA $_s ${RJSHA[$_s]}"; done
    python3 ./plan_rejoin.py budget-report "$PLAN"
    for _st in "${RJ_STAGES[@]}"; do [ "$_st" = t ] || python3 ./plan_rejoin.py draw "$_st" | grep '^REJOIN-DRAW'; done
    echo "TOOLS-MANIFEST $(sha256sum "$SD/TOOLS-MANIFEST.sha256" 2>/dev/null | cut -d' ' -f1)"
  } > "$RUN/AMENDMENT-REJOIN.txt"
  cat "$RUN/AMENDMENT-REJOIN.txt"
  persist; echo "LD-ALL-REHEARSAL-DONE"; exit 0
fi
for _st in "${RJ_STAGES[@]}"; do
  stagerj "$_st"; _rc=$?
  case "$_rc" in 0) ;; 7|8) RJ_CUT+=("$_st(rc=$_rc)") ;; *) RJ_BAD+=("$_st(rc=$_rc)") ;; esac
done
{
  echo "LEG-REJOIN GUARD (plan $PLAN): suites/TESTS.txt, one score.txt per stage"
  for _st in "${RJ_STAGES[@]}"; do
    echo "== $_st"; grep -aE '^(REJOINREPORT stage=[a-z0-9]+ plan|REJOINVOIDS|REJOINSTAGE|STOPS-REJOIN|RJFIX|OWSUM|OWPAIR|HSROW|HSPRED|HSBASE|HSBIND|HSINC|HSPAIR|FSOVER-REPORT|TSEND-ECHO|RRATIO|RSTAGE)' "$RUN/$(python3 ./plan_rejoin.py stage-dir "$_st")/score.txt" 2>/dev/null
  done
  python3 ./s_rejoin.py final "$PLAN" $(for _st in "${RJ_STAGES[@]}"; do echo "$RUN/$(python3 ./plan_rejoin.py stage-dir "$_st")/score.txt"; done)
} > "$RUN/score.txt"
era "LD-ALL end plan $PLAN stages=${RJ_STAGES[*]} not-ok=${RJ_BAD[*]:-none} cut-at-LD_HARD=${RJ_CUT[*]:-none} raptorpath=$(pgrep -xc raptorpath) netns=$(sudo -n ip netns list 2>/dev/null | grep -c '^rp-')"
if [ "${#RJ_BAD[@]}" = 0 ] && [ "${#RJ_CUT[@]}" = 0 ]; then touch "$RUN/DONE-ALL"; persist; echo "LD-ALL-DONE"; exit 0; fi
# A session cut at LD_HARD with no stage failing is TRUNCATED-ALL: never a pass (REJOINFINAL reads NOT SHOWN) and not a failure (exit 7). Any other not-ok stage is FAILED-ALL.
if [ "${#RJ_BAD[@]}" = 0 ]; then era "LD-ALL TRUNCATED: plan $PLAN cut at LD_HARD: ${RJ_CUT[*]} (not a pass, not a failure)"; touch "$RUN/TRUNCATED-ALL"; persist; echo "LD-ALL-TRUNCATED"; exit 7; fi
fail_all "plan $PLAN: stages not run to the end: ${RJ_BAD[*]}${RJ_CUT[*]:+; cut at LD_HARD: ${RJ_CUT[*]}}"
