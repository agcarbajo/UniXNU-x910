#!/bin/zsh
# window22: ci3 = r44 + v130 + addon app37 (mtllib of six iPadOS 27 metallibs) + ADT bl8; then a scan of the Data store for the mtllib
# report lines. Restores use10.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=300 PHOTOS_EVERY=60 zsh round.sh $P/r44-kernel.macho "$C/x910-ufs-root-v130-ipados27-use10t.toml" ci3 $P/app37 $P/bl8k/kernel.macho.adt > $R/round-ci3.log 2>&1
echo "CI3-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-ci3.log
twrp || { echo NO-TWRP; exit 1; }
SCAN_MAX=60 python3 $R/scan27_str.py 'mtllib /' 2>&1 | tail -60 | cut -c1-900
