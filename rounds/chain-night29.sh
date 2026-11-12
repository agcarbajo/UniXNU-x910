#!/bin/zsh
# 09:58: rot10 (168) after rot9 (chain28). File checks only. rounds/STOP-CHAIN19 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN28 window167 end\|CHAIN28 stopped" $R/chain-night28.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN19 ] && { echo "CHAIN29 stopped before window168"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window168.sh > window168.out 2>&1; echo "CHAIN29 window168 end $(date +%H:%M:%S) $(tail -1 window168.out)"
