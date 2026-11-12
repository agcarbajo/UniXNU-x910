#!/bin/zsh
# Queue (2026-11-10 07:55): once chain21 runs rot4 (162), stop it after that (STOP-CHAIN11); then rot5 (163: r72 + rot5a = SSC client,
# autorot, Meteo app), then perf50a (148), perf47a/b (145). rounds/STOP-CHAIN12 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until pgrep -f "window162.sh" > /dev/null || ! pgrep -f "chain-night21.sh" > /dev/null; do sleep 10; done
touch $R/STOP-CHAIN11
while pgrep -f "chain-night21.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN11
until grep -q "BUILD-r72-OK\|BUILD-r72-FAILED" $R/build-r72.out 2>/dev/null || grep -q "skipped\|failed" $R/build-r72-after.out 2>/dev/null; do sleep 15; done
until [ -f $P/rot5a/wifi-addon.json ] || ! pgrep -f "make-x910-wifi-addon27.py.*rot5a" > /dev/null; do sleep 15; done
LIST="148 145"
grep -q "BUILD-r72-OK" $R/build-r72.out 2>/dev/null && [ -f $P/rot5a/wifi-addon.json ] && LIST="163 148 145" || echo "CHAIN22 rot5 skipped (r72 or rot5a missing)"
for w in ${=LIST}; do
  [ -f $R/STOP-CHAIN12 ] && { echo "CHAIN22 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN22 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
