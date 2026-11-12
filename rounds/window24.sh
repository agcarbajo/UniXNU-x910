#!/bin/zsh
# window24: ci5 = r44 + v130 + addon app39 + ADT bl8; then scans of the Data store for the cibundle/citest/icon report lines and a Data
# copy (Logs/x910-cibundle-*.txt, x910-citest-*.txt). Restores use10.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; B=${X910_BACKUP:-/Volumes/DATA/x910-data27-backup}
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=420 PHOTOS_EVERY=60 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" ci5 $P/app39 $P/bl8k/kernel.macho.adt > $R/round-ci5.log 2>&1
echo "CI5-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-ci5.log
twrp || { echo NO-TWRP; exit 1; }
rm -f $B/store-ci5.img; python3 $R/backup27_store.py $B/store-ci5.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-ci5.img $B/data27-ci5.img 2>&1 | tail -1
echo "BACKUP-DONE $(date +%H:%M)"
