#!/bin/zsh
# Queue (2026-11-10 08:12): chain21 runs rot4 (162) and stops after it (STOP-CHAIN11 set now); then rot5 (163: r72 + rot5a), perf50a (148),
# perf47a/b (145). Waits on files only (a pgrep pattern matched a waiter's own command line at 08:00). rounds/STOP-CHAIN13 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "CHAIN21 stopped before window148\|CHAIN21 window148" $R/chain-night21.out 2>/dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN11
LIST="148 145"
grep -q "BUILD-r72-OK" $R/build-r72.out 2>/dev/null && [ -f $P/rot5a/wifi-addon.json ] && LIST="163 148 145" || echo "CHAIN23 rot5 skipped (r72 or rot5a missing)"
for w in ${=LIST}; do
  [ -f $R/STOP-CHAIN13 ] && { echo "CHAIN23 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN23 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
