#!/bin/zsh
# 11:05: rot14 (172) after rot13 (window171). File checks only. rounds/STOP-CHAIN22 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "WINDOW171-DONE\|NO-TWRP" $R/window171.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN22 ] && { echo "CHAIN32 stopped before window172"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window172.sh > window172.out 2>&1; echo "CHAIN32 window172 end $(date +%H:%M:%S) $(tail -1 window172.out)"
