#!/bin/zsh
# window20: gl1 = r44 + v131 (use10t args - x910-audio + x910-el0-nojop=1) + addon app35 (gltest, citest gl, Geometry Dash) + ADT bl8.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=15 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v131-ipados27-gl1.toml" gl1 $P/app35 $P/bl8k/kernel.macho.adt > $R/round-gl1.log 2>&1
echo "GL1-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-gl1.log
