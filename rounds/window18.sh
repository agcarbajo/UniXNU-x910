#!/bin/zsh
# window18 (2026-11-07 morning): use10t2 = r44 (r43 + bl11: panel max 500 nits) + v130 + addon use10t + ADT bl8: the use10 validation with
# the brighter nits-to-DCS mapping. Then a Data backup + image (GeometryJump .ips of gd2, use10t/use10t2 logs). Restores use10 (r43).
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"; B=${X910_BACKUP:-/Volumes/DATA/x910-data27-backup}
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=840 PHOTOS_EVERY=15 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" use10t2 $P/use10t $P/bl8k/kernel.macho.adt > $R/round-use10t2.log 2>&1
echo "USE10T2-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-use10t2.log
twrp || { echo NO-TWRP; exit 1; }
python3 $R/backup27_store.py $B/store-morning.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-morning.img $B/data27-morning.img 2>&1 | tail -1
echo "BACKUP-DONE $(date +%H:%M)"
