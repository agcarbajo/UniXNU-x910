#!/bin/zsh
# window17 (2026-11-07 morning): use10t = r43 + v130 (use10 args with x910-helper=1, ping 720, no x910-apps) + addon use10t (use10 files +
# validation script: landscape lock screen, unlock, brightness 0.7, Safari/Files/Calendar/Settings by FrontBoard) + ADT bl8. Photos every
# 15 s. Then seal use10k (make-use10.sh r43); APPROVED is written by hand after checking the round. Restores use9.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=840 PHOTOS_EVERY=15 zsh round.sh $P/r43-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" use10t $P/use10t $P/bl8k/kernel.macho.adt > $R/round-use10t.log 2>&1
echo "USE10T-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-use10t.log
zsh $R/make-use10.sh $P/r43-kernel.macho
