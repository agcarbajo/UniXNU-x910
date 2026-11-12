#!/bin/zsh
# window15 (after the owner's Mac reboot, 2026-11-07): finish launch3 (round_finish.sh), then bl10 (r42 + v122 + app29 + ADT bl8),
# a Data backup + image, rot3 (r42 + v121 + app32). Each round restores use9.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; B=${X910_BACKUP:-/Volumes/DATA/x910-data27-backup}
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
zsh $R/round_finish.sh launch3 "$C/x910-ufs-root-v126-ipados27-launch3.toml" > $R/round-launch3-finish.log 2>&1
echo "LAUNCH3-FINISHED $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-FINISH-DONE|NO-TWRP' $R/round-launch3-finish.log
twrp || { echo NO-TWRP; exit 1; }
# perf5 (lat1: backboardd renders ~5 full-screen GMEM passes per heavy frame, each loading and storing the 21.9 MB linear surface;
# the same passes in system memory cost 40-65 % less): launch3 - sheng-buttons + sheng-tum=s (Turnip: every pass in system memory).
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=30 zsh round.sh $P/r42-kernel.macho "$C/x910-ufs-root-v127-ipados27-perf5.toml" perf5 $P/app28 > $R/round-perf5.log 2>&1
echo "PERF5-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-perf5.log
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=20 zsh round.sh $P/r42-kernel.macho "$C/x910-ufs-root-v122-ipados27-bl9.toml" bl10 $P/app29 $P/bl8k/kernel.macho.adt > $R/round-bl10.log 2>&1
echo "BL10-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-bl10.log
zsh $R/window14.sh
