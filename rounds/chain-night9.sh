#!/bin/zsh
# Queue (2026-11-10 05:10): after sw6 (chain2): ram3 (151, 10 GiB), perf51a (149), perf52a (150), perf48a/b (146), perf50a (148),
# perf49a (147), perf47a/b (145).
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN2 sw6 end\|CHAIN2-STOP" $R/chain-night2.out 2>/dev/null; do sleep 15; done
for w in 151 149 150 146 148 147 145; do
  [ -f $R/STOP-CHAIN ] && { echo "CHAIN9 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN9 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
