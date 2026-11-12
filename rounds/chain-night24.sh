#!/bin/zsh
# Queue (2026-11-10 08:33): chain23 stops after rot5 (STOP-CHAIN13); then rot6 (164: r72 + rot6a, registry writes), perf50a (148),
# perf47a/b (145). File checks only. rounds/STOP-CHAIN14 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN23 stopped before window148\|CHAIN23 window148" $R/chain-night23.out 2>/dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN13
for w in 164 148 145; do
  [ -f $R/STOP-CHAIN14 ] && { echo "CHAIN24 stopped before window$w"; exit 0; }
  cd $R && X910_ROOT=~/x910-work/ipados zsh window$w.sh > window$w.out 2>&1; echo "CHAIN24 window$w end $(date +%H:%M:%S) $(tail -1 window$w.out)"
done
