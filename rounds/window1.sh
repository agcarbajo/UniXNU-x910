#!/bin/zsh
# Hold window after night25 (bl8): Data store scans (gd1 helper lines, dasd crash report), rot1 (r32 + v106 + app22: backboardd
# CA_MAIN_DISPLAY_ORIENTATION=1, helper orient), use6t (r34 + v108 = use4 + x910-audio=1, ping 600 + app16), then release night26b.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; A="/Volumes/DATA/Proyectos/x910/iPad OS/artifacts/scans-$(date +%Y%m%d)"
mkdir -p "$A"
until /usr/bin/grep -q 'NIGHT25-DONE\|R32-MISSING\|APP18-MISSING' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bl3h387zn.output 2>/dev/null; do sleep 30; done
for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== SCANS $(date +%H:%M)"
python3 $R/scan27_ctx.py 220 150 'gd-open' 'open-fbs com.robtop' 'X910HELPER 3' 'X910HELPER 4' > "$A/helper-gd1.txt" 2>&1; echo "scan1 rc=$? $(head -1 "$A/helper-gd1.txt")"
python3 $R/scan27_ctx.py 3500 6 '"procName" : "dasd"' '"procName":"dasd"' > "$A/dasd-ips.txt" 2>&1; echo "scan2 rc=$? $(head -1 "$A/dasd-ips.txt")"
python3 $R/scan27_ctx.py 3500 4 '"procName" : "GeometryJump"' '"procName":"GeometryJump"' > "$A/gd-ips.txt" 2>&1; echo "scan3 rc=$? $(head -1 "$A/gd-ips.txt")"
for L in rot1:r32:v106:app22 use6t:r34:v108:app16; do
  N=${L%%:*}; rest=${L#*:}; K=${rest%%:*}; rest=${rest#*:}; V=${rest%%:*}; AD=${rest#*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  PHOTOS_TOTAL=900 PHOTOS_EVERY=20 zsh $R/round.sh $P/$K-kernel.macho "$C/x910-ufs-root-$V-ipados27-$N.toml" $N $P/$AD 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$N-END $(date +%H:%M)"
done
rm -f $R/HOLD-night26
echo WINDOW1-DONE
