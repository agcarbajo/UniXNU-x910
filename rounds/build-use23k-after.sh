#!/bin/zsh
P=~/x910-build/27/x910-payload; R=$P/rounds
until [ -f $P/use23a/wifi-addon.json ] || grep -q "Traceback" $R/addon-use23a.log 2>/dev/null; do sleep 10; done
[ -f $P/use23a/wifi-addon.json ] || { echo "no use23a"; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados zsh make-use23.sh $P/r79-kernel.macho
