#!/bin/bash
# drive.sh ROWFILE : each line "name bin np load dur oat odur [ENV=..]..."  (scripts copied container-local first)
mkdir -p /runs/scripts; cp -f /sq/src/exp.sh /sq/src/summ.py "$1" /runs/scripts/
ROWS=/runs/scripts/$(basename "$1")
[ -e /runs/stock-bin ] || cp /sq/src/raptorpath-bin /runs/stock-bin
[ -e /runs/diag-bin ] || cp /sq/src-diag/raptorpath-bin /runs/diag-bin
chmod +x /runs/*-bin
while read -r name bin np load dur oat odur rest; do
  [ -z "$name" ] && continue; [ "${name:0:1}" = "#" ] && continue
  echo "== $name $(date +%T)"
  env $rest bash /runs/scripts/exp.sh /runs/$bin-bin /runs/$name $np $load $dur $oat $odur > /runs/$name.drv 2>&1
  tail -1 /runs/$name.drv
done < "$ROWS"
