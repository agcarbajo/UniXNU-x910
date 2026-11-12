#!/bin/zsh
# window14 (2026-11-07 night): a Data backup + image (the unified log of bl10/launch3/rot2: CoreBrightness after the calibration fix,
# the blank widgets' renderers), then rot3 (r42 + v121 + app32: CA_MAIN_DISPLAY_ORIENTATION=1 + etc/x910/orientation = 4 held by the
# helper from its start; touchrot 1/2/3 home swipes and two Control Center swipes; photos every 10 s). Restores use9.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; B=${X910_BACKUP:-/Volumes/DATA/x910-data27-backup}
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
python3 $R/backup27_store.py $B/store-night2.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-night2.img $B/data27-night2.img 2>&1 | tail -1
echo "BACKUP-DONE $(date +%H:%M)"
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=10 zsh round.sh $P/r42-kernel.macho "$C/x910-ufs-root-v121-ipados27-use9t.toml" rot3 $P/app32 > $R/round-rot3.log 2>&1
echo "ROT3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-rot3.log
