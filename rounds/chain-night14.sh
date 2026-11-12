#!/bin/zsh
# Queue (2026-11-10 06:19): after chain13 stops (STOP-CHAIN3, after perf52a): perf50a tile shaders off (148), perf49a forcecb (147),
# rot1 FastRPC sensors attach (157), perf48a/b lean (146), perf47a/b preempt (145), sw9 snapshot without orientation (155).
R=~/x910-build/27/x910-payload/rounds
while pgrep -f "chain-night13.sh" > /dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN3
for w in 148 147 157 146 145 155; do
  [ -f $R/STOP-CHAIN4 ] && { echo "CHAIN14 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN14 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
