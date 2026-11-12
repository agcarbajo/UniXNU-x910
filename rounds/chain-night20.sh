#!/bin/zsh
# Once chain18 has started sw11 (window160): stop it after sw11 and continue with sw9 (155, no CA_MAIN_DISPLAY_ORIENTATION), then
# perf48a/b (146), perf50a (148), perf47a/b (145). rounds/STOP-CHAIN10 stops it.
R=~/x910-build/27/x910-payload/rounds
until pgrep -f "window160.sh" > /dev/null || grep -q "CHAIN18 r69 failed\|stopped" $R/chain-night18.out 2>/dev/null; do sleep 10; done
touch $R/STOP-CHAIN8
while pgrep -f "chain-night18.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN8
until grep -q "BUILD-r70-OK\|BUILD-r70-FAILED" $R/build-r70.out 2>/dev/null; do sleep 15; done
for w in 161 155 146 148 145; do
  [ -f $R/STOP-CHAIN10 ] && { echo "CHAIN20 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN20 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
