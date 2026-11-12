#!/bin/zsh
# Day chain 17: bks1 = r27 + v86 + app14 (backlight service as published; helper reads/sets BackBoardServices brightness, then unlock,
# Settings, Control Center, and watches the brightness for 60 s forwarding it to the panel); bks2 = the same with v97
# (sheng-backlight-control=0: no AppleARMBacklight conformance, no backlight-control) to see whether touches work then.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until [ -f $P/app14/wifi-addon.json ]; do sleep 20; done
for spec in "bks1 v86-ipados27-bl1" "bks2 v97-ipados27-bks2"; do
  set -- ${=spec}; L=$1; M=$2
  for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $L $(date +%H:%M)"
  zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-$M.toml" $L $P/app14 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$L-END $(date +%H:%M)"
done
echo NIGHT17-DONE
