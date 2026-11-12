#!/bin/zsh
# After chain14: rerun perf50a (148; its first run failed to seal: Mac disk full).
R=~/x910-build/27/x910-payload/rounds
while pgrep -f "chain-night14.sh" > /dev/null; do sleep 15; done
[ -f $R/STOP-CHAIN5 ] && exit 0
cd $R && X910_ROOT=~/x910-work/ipados zsh window148.sh > window148.out 2>&1; echo "CHAIN15 window148 end $(date +%H:%M:%S) $(tail -1 window148.out)"
