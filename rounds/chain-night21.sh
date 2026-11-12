#!/bin/zsh
# Queue (2026-11-10 07:45): chain20 stops after its current window (STOP-CHAIN10); then rot4 (162, needs r71 + addon rot4a), then the
# rest of chain20: perf50a (148), perf47a/b (145). rounds/STOP-CHAIN11 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
while pgrep -f "chain-night20.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN10
until grep -q "BUILD-r71-OK\|BUILD-r71-FAILED" $R/build-r71.out 2>/dev/null; do sleep 15; done
until [ -f $P/rot4a/wifi-addon.json ] || ! pgrep -f "make-x910-wifi-addon27.py.*rot4a" > /dev/null; do sleep 15; done
LIST="148 145"
grep -q "BUILD-r71-OK" $R/build-r71.out && [ -f $P/rot4a/wifi-addon.json ] && LIST="162 148 145" || echo "CHAIN21 rot4 skipped (r71 or rot4a missing)"
for w in ${=LIST}; do
  [ -f $R/STOP-CHAIN11 ] && { echo "CHAIN21 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN21 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
