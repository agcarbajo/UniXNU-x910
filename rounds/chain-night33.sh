#!/bin/zsh
# 11:22: use23t (173) after rot14 (172) once addon use23a exists. File checks only. rounds/STOP-CHAIN23 stops it.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "WINDOW172-DONE\|NO-TWRP" $R/window172.out 2>/dev/null; do sleep 10; done
n=0; until [ -f $P/use23a/wifi-addon.json ] || [ $n -ge 90 ]; do sleep 10; n=$((n+1)); done
[ -f $P/use23a/wifi-addon.json ] || { echo "CHAIN33 no use23a"; exit 1; }
[ -f $R/STOP-CHAIN23 ] && { echo "CHAIN33 stopped before window173"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window173.sh > window173.out 2>&1; echo "CHAIN33 window173 end $(date +%H:%M:%S) $(tail -1 window173.out)"
