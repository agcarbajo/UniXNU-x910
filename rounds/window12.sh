#!/bin/zsh
# window12 (2026-11-07 night, performance): lat1 (r40 + v124 = launch2 - log groups - battery/buttons + sheng-diag=1 sheng-gpu-trace=1
# sheng-diag-export=392; addon app28 = the 8-launch script): per-pass GPU time (Turnip), per-job CP start/end, display fence polls;
# the export region is read from TWRP after the round. Then perf4 (r40 + v125 = launch2 - sheng-buttons + x910-ddr-vote=8191; addon
# app31 = app28 + TU_DEBUG=nocb on backboardd, i.e. the compositor may render in tile memory): A/B against launch2's fps rows.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
twrp() { for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=30 zsh round.sh $P/r40-kernel.macho "$C/x910-ufs-root-v124-ipados27-lat1.toml" lat1 $P/app28 > $R/round-lat1.log 2>&1
echo "LAT1-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-lat1.log
twrp || { echo NO-TWRP; exit 1; }
D=$(ls -d "$ROOT"/artifacts/ipados27-logs/lat1/untagged-* | head -1)
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} exec-out dd if=/dev/block/sda bs=4096 skip=233070592 count=65536 2>/dev/null | head -c 268435456 > $D/export.bin
ls -la $D/export.bin
cd "$ROOT" && python3 tools/x910_log27_export.py $D/log.bin $D/export.bin $D/run 2>&1 | tail -3
echo "EXPORT-DONE $(date +%H:%M)"
twrp || { echo NO-TWRP; exit 1; }
cd $R && PHOTOS_TOTAL=720 PHOTOS_EVERY=30 zsh round.sh $P/r40-kernel.macho "$C/x910-ufs-root-v125-ipados27-perf4.toml" perf4 $P/app31 > $R/round-perf4.log 2>&1
echo "PERF4-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED' $R/round-perf4.log
