#!/bin/zsh
# window21: ci2 = r44 + v130 (use10t args) + addon app36 (citest with SHENG_LOG_GPU=1, outputs to Logs/x910-citest-<pid>.txt) + ADT bl8,
# then a Data copy + image to read those files. Restores use10.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; B=${X910_BACKUP:-/Volumes/DATA/x910-data27-backup}
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=600 PHOTOS_EVERY=30 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" ci2 $P/app36 $P/bl8k/kernel.macho.adt > $R/round-ci2.log 2>&1
echo "CI2-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-ci2.log
twrp || { echo NO-TWRP; exit 1; }
rm -f $B/store-ci2.img; python3 $R/backup27_store.py $B/store-ci2.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-ci2.img $B/data27-ci2.img 2>&1 | tail -1
echo "BACKUP-DONE $(date +%H:%M)"
