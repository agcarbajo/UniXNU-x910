#!/bin/zsh
# 09:33: rot9 (167) after rot8 (chain27). File checks only. rounds/STOP-CHAIN18 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN27 window166 end\|CHAIN27 stopped\|CHAIN27 r73 failed" $R/chain-night27.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN18 ] && { echo "CHAIN28 stopped before window167"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window167.sh > window167.out 2>&1; echo "CHAIN28 window167 end $(date +%H:%M:%S) $(tail -1 window167.out)"
