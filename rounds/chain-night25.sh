#!/bin/zsh
# 08:36: chain24 must run only rot6 (164): perf50a (148) already ran in chain23. Stop chain24 once 164 starts (STOP-CHAIN14), then run
# perf47a/b (145) after chain24 ends. rounds/STOP-CHAIN15 stops it. File checks only.
R=~/x910-build/27/x910-payload/rounds
until [ -f $R/window164.out ] && [ $R/window164.out -nt $R/chain-night25.sh ]; do sleep 10; done
touch $R/STOP-CHAIN14
until grep -q "CHAIN24 stopped\|CHAIN24 window148" $R/chain-night24.out 2>/dev/null; do sleep 10; done
rm -f $R/STOP-CHAIN14
[ -f $R/STOP-CHAIN15 ] && { echo "CHAIN25 stopped before window145"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window145.sh > window145.out 2>&1; echo "CHAIN25 window145 end $(date +%H:%M:%S) $(tail -1 window145.out)"
