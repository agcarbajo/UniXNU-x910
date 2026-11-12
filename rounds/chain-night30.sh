#!/bin/zsh
# 10:15: rot11 (169) after rot10b. File checks only. rounds/STOP-CHAIN20 stops it.
R=~/x910-build/27/x910-payload/rounds
until grep -q "rot10b end" $R/chain-night29.out 2>/dev/null; do sleep 10; done
[ -f $R/STOP-CHAIN20 ] && { echo "CHAIN30 stopped before window169"; exit 0; }
cd $R && X910_ROOT=~/x910-work/ipados zsh window169.sh > window169.out 2>&1; echo "CHAIN30 window169 end $(date +%H:%M:%S) $(tail -1 window169.out)"
