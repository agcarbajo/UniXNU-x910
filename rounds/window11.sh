#!/bin/zsh
# window11 (2026-11-07 night): bl9 (r40 + v122 + app29 + ADT bl8: brightness through CoreBrightness out of VM mode + ico2 icon/CI
# diagnostics), then a Data backup + rebuilt image for the offline unified log (CoreBrightness, iconservicesagent), then rot2 (r40 +
# v121 + app30: CA_MAIN_DISPLAY_ORIENTATION=1 on backboardd + orientwait 4, grid / lock-screen editor photos). Each round restores
# the use state (use9 once APPROVED).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; B=/Volumes/DATA/x910-data27-backup
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=20 zsh round.sh $P/r40-kernel.macho "$C/x910-ufs-root-v122-ipados27-bl9.toml" bl9 $P/app29 $P/bl8k/kernel.macho.adt > $R/round-bl9.log 2>&1
echo "BL9-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-bl9.log
twrp || { echo NO-TWRP; exit 1; }
python3 $R/backup27_store.py $B/store-bl9.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-bl9.img $B/data27-bl9.img 2>&1 | tail -1
echo "BACKUP-DONE $(date +%H:%M)"
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=20 zsh round.sh $P/r40-kernel.macho "$C/x910-ufs-root-v121-ipados27-use9t.toml" rot2 $P/app30 > $R/round-rot2.log 2>&1
echo "ROT2-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-rot2.log
