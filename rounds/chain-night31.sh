#!/bin/zsh
# 10:28: rot12 (170) after rot11 (chain30). File checks only. rounds/STOP-CHAIN21 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN30 window169 end\|CHAIN30 stopped" $R/chain-night30.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN21 ] && { echo "CHAIN31 stopped before window170"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window170.sh > window170.out 2>&1; echo "CHAIN31 window170 end $(date +%H:%M:%S) $(tail -1 window170.out)"
