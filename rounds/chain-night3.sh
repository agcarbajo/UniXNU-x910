#!/bin/zsh
# After chain-night2 (sw6): perf47a/b (window145, ring preemption off / mode 1).
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN2 sw6 end\|CHAIN2-STOP" $R/chain-night2.out 2>/dev/null; do sleep 15; done
cd $R && X910_ROOT=~/x910-work/ipados zsh window145.sh > window145.out 2>&1
echo "CHAIN3 perf47 end $(date +%H:%M:%S) $(tail -1 window145.out)"
