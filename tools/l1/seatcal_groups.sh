#!/bin/bash
# The seat calibration's group loop (docs/derivations/seat-calibration-registration.md sections 1, 2, 4; plan_seatcal.py, s_seatcal.py). SOURCED by loopdiag_battery.sh (SC=1: plans scK1 scK2) after run_one
# and the plan-69 helpers are defined; it REDEFINES plan69() so the battery's own `plan69 0` / `plan69 1` calls run this design: group by group, each group = its seat step, then its rows in the registered order.
# Seat step (plan_seatcal.py group-step): K2 removes and installs BOTH files fresh before EVERY group; K1 does it for all six copies before group 0 and again before group 6 (the re-install, same paths, no extra rows);
# every other group only records the copies' state. Every seat of the stage gets one line per group attempt in $OUTDIR/installs.txt (the parser's install witness) and in the ledger:
#   SEATCAL-INSTALL stage=K1 group=0 attempt=1 seat=K1 step=install path=<p> sha256=<hex> inode=<n> epoch=<unix s, ns>
# `epoch` is the time of the seat's last install (sub-second: two fast groups must not tie), `inode` the file's inode now (recorded, never asserted: rm + install may hand the same number back).
# Replacement (plan_seatcal.py replace-group): a replaceable void re-runs the WHOLE group in its registered order (attempt 2, its per-row logs a11 / a12 ..), at most 2 groups a stage, a crash row never, and only with
# min-repl seconds left before LD_HARD. The ledger keeps both attempts; the scorers read the last complete one.
# Needs from the environment (the envelope passes them through sudo): LD_SEATCAL_SRC (the one source file), LD_BIN_<seat> / LD_SHA_<seat> of every seat of the stage (LD_SEATS69), LD_OUTDIR.

sc_epoch() { date +%s.%N; }

sc_seat_step() { # stage group attempt step    (install | check)
  local st="$1" g="$2" att="$3" step="$4" s bv sv p want got ino ep sf
  [ -n "${LD_SEATCAL_SRC:-}" ] && [ -f "$LD_SEATCAL_SRC" ] || { echo "ABORT-SEAT seatcal: LD_SEATCAL_SRC (the one source file) is unset or missing" >> "$OUT"; _lb_say "ABORT-SEAT seatcal source file missing -- battery stopped"; exit 5; }
  for s in ${LD_SEATS69:?LD_SEATS69}; do
    bv="LD_BIN_$s"; sv="LD_SHA_$s"; p="${!bv:-}"; want="${!sv:-}"; sf="$OUTDIR/install-epoch-$s"
    [ -n "$p" ] && [ -n "$want" ] || { echo "ABORT-SEAT seatcal: $bv / $sv unset" >> "$OUT"; _lb_say "ABORT-SEAT seatcal seat $s unset -- battery stopped"; exit 5; }
    if [ "$step" = install ]; then
      [ "$(sha256sum "$LD_SEATCAL_SRC" | cut -d' ' -f1)" = "$want" ] || { echo "ABORT-SEAT seatcal: the source file $LD_SEATCAL_SRC is not the pinned file $want" >> "$OUT"; _lb_say "ABORT-SEAT seatcal source sha -- battery stopped"; exit 5; }
      sudo -n rm -f "$p" && sudo -n install -m 0755 -o root -g root "$LD_SEATCAL_SRC" "$p" || { echo "ABORT-SEAT seatcal: cannot install $s at $p" >> "$OUT"; _lb_say "ABORT-SEAT seatcal install -- battery stopped"; exit 5; }
      sc_epoch > "$sf"
    fi
    ep="$(cat "$sf" 2>/dev/null)"; [ -n "$ep" ] || ep=0
    got="$(sha256sum "$p" 2>/dev/null | cut -d' ' -f1)"; ino="$(stat -c %i "$p" 2>/dev/null)"
    [ "$got" = "$want" ] || { echo "ABORT-SEAT seatcal: seat $s at $p hashes to ${got:-<missing>}, not the pin $want" >> "$OUT"; _lb_say "ABORT-SEAT seatcal seat $s sha -- battery stopped"; exit 5; }
    echo "SEATCAL-INSTALL stage=$st group=$g attempt=$att seat=$s step=$step path=$p sha256=$got inode=${ino:-0} epoch=$ep" | tee -a "$OUTDIR/installs.txt" >> "$OUT"
  done
}

sc_run_group() { # stage group attempt step smoke   (rows come from the global array grp_rows)
  local st="$1" g="$2" att="$3" step="$4" line cell store arm seed rep
  echo "SEATCAL-GROUP stage=$st group=$g attempt=$att step=$step $(date -u +%T)" >> "$OUT"
  sc_seat_step "$st" "$g" "$att" "$step"
  export LD_SEATCAL_GROUP="$g" LD_SEATCAL_ATTEMPT="$att"
  for line in "${grp_rows[@]}"; do
    read -r _g cell store arm seed rep <<< "$line"
    run_one "$cell" "$arm" "$seed" "$rep" "$store"
  done
}

sc_group() { # stage group smoke    (a group's first run, then its whole re-run when the ledger says so)
  local st="$1" g="$2" smk="$3" step why left
  step="$(python3 "$P69PY" group-step "$PLAN" "$g" $smk)"
  ATTEMPT_OFF=0
  sc_run_group "$st" "$g" 1 "$step"
  [ -n "$smk" ] && return 0
  if why="$(python3 "$P69PY" replace-group "$PLAN" "$OUT" "$g")"; then
    left=$(( ${LD_HARD:-9999999999} - $(date +%s) ))
    if [ "$left" -lt "$(python3 "$P69PY" min-repl)" ]; then echo "SEATCAL-NOREPLACE group=$g reason=$why: ${left}s before LD_HARD (need $(python3 "$P69PY" min-repl))" >> "$OUT"; return 0; fi
    echo "REPLACE69 group=$g reason=$why $(date -u +%T)" >> "$OUT"
    ATTEMPT_OFF=10      # the re-run's per-row logs are a11 / a12: the void group's a1 / a2 stay as evidence
    sc_run_group "$st" "$g" 2 "$step"
    ATTEMPT_OFF=0
  fi
}

plan69() { # smoke -> the whole table (0), or the smoke rows (1)
  local -a tbl grp_rows
  local line g cur="" smk="" st="${PLAN#sc}"
  [ "$1" = "1" ] && smk=smoke
  mapfile -t tbl < <(python3 "$P69PY" plan-g "$PLAN" $smk)
  [ "${#tbl[@]}" -gt 0 ] && [ "${#tbl[@]}" -eq "$(python3 "$P69PY" count "$PLAN" $smk)" ] || { echo "ABORT-PLAN69 table has ${#tbl[@]} rows (plan_seatcal.py count disagrees)" >> "$OUT"; exit 3; }
  python3 "$P69PY" draw "$st" >> "$OUT"      # the realised table and its sha256 (SEATCAL-DRAW), in the ledger at the start of the stage
  grp_rows=()
  for line in "${tbl[@]}"; do
    read -r g _ <<< "$line"
    if [ -n "$cur" ] && [ "$g" != "$cur" ]; then sc_group "$st" "$cur" "$smk"; grp_rows=(); fi
    cur="$g"; grp_rows+=("$line")
  done
  sc_group "$st" "$cur" "$smk"
  if [ "$1" != "1" ]; then
    echo "BLOCK-COMPLETE ${#tbl[@]} slots $(date -u +%FT%TZ)" >> "$OUT"
    BLOCK=1
  fi
}
