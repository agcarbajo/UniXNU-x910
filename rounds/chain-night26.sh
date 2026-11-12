#!/bin/zsh
# 08:53: after rot6 (164) and chain24's stop: rot7 (165). File checks only. rounds/STOP-CHAIN16 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN24 stopped\|CHAIN24 window148" $R/chain-night24.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN16 ] && { echo "CHAIN26 stopped before window165"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window165.sh > window165.out 2>&1; echo "CHAIN26 window165 end $(date +%H:%M:%S) $(tail -1 window165.out)"
