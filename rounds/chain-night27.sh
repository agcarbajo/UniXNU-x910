#!/bin/zsh
# 09:08: rot8 (166) after rot7 (chain26) once r73 is built. File checks only. rounds/STOP-CHAIN17 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "CHAIN26 window165 end\|CHAIN26 stopped" $R/chain-night26.out 2>/dev/null; do sleep 10; done
until grep -q "BUILD-r73-OK\|BUILD-r73-FAILED" $R/build-r73.out 2>/dev/null; do sleep 15; done
grep -q "BUILD-r73-OK" $R/build-r73.out || { echo "CHAIN27 r73 failed"; exit 1; }
[ -f $R/STOP-CHAIN17 ] && { echo "CHAIN27 stopped before window166"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window166.sh > window166.out 2>&1; echo "CHAIN27 window166 end $(date +%H:%M:%S) $(tail -1 window166.out)"
