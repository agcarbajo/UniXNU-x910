#!/bin/zsh
# Window 9: after files3's round finishes: perf0c = r36 + v103 (no audio, log-power: is the P-core at 100 % without x910-audio?), then a
# read-only backup of the Data store and the rebuilt Data image (helper report, Files container) for offline analysis.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; B=/Volumes/DATA/x910-data27-backup
while pgrep -f 'round.sh .*r36-kernel.macho .*files3' >/dev/null; do sleep 10; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND perf0c $(date +%H:%M)"
zsh $R/round.sh $P/r36-kernel.macho "$C/x910-ufs-root-v103-ipados27-perf0.toml" perf0c $P/app19 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-260
echo "ROUND-perf0c-END $(date +%H:%M)"
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
rm -f $B/store-latest.img $B/data27-latest.img
python3 $R/backup27_store.py $B/store-latest.img 2>&1 | tail -1
python3 $R/build27_data_image.py $P/adsp2/x910-data27.dbr $B/store-latest.img $B/data27-latest.img 2>&1 | tail -1
echo WINDOW9-DONE
