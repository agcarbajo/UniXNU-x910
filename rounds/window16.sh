#!/bin/zsh
# window16 (2026-11-07 morning): gd2 = r43 (nojop1: x910-el0-nojop=1 runs arm64 threads at EL0 with PAC off) + v128 (use9t args -
# x910-audio + x910-el0-nojop=1) + app33 (Geometry Dash 0755, helper opens it twice and taps). Photos every 15 s. Restores use9.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=15 zsh round.sh $P/r43-kernel.macho "$C/x910-ufs-root-v128-ipados27-gd2.toml" gd2 $P/app33 > $R/round-gd2.log 2>&1
echo "GD2-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-gd2.log
