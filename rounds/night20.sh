#!/bin/zsh
# Day chain 20 (after the UEFI hang of 08:42): once the tablet is back in TWRP, restore use4 (the ESP holds the bks2 test state), then
# amp1 (r29 + v98 + app14) and bl7 (r27 + v86 + app14 + bl7 ADT), each restoring use4 after.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
until adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q .; do sleep 20; done
echo "tablet back in TWRP $(date +%H:%M)"
cd "$ROOT" && zsh $R/restore-use2.sh $P/bks2k "$C/x910-ufs-root-v97-ipados27-bks2.toml" 2>&1 | /usr/bin/grep -i 'restoring\|status\|replaced\|RESTORE\|Error' | cut -c1-160
for spec in "amp1 r29 v98-ipados27-amp1 -" "bl7 r27 v86-ipados27-bl1 $HOME/x910-build/27/x910-payload-bl7/kernel.macho.adt"; do
  set -- ${=spec}; L=$1; K=$2; M=$3; A=$4
  for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $L $(date +%H:%M)"
  if [ "$A" = "-" ]; then zsh $R/round.sh $P/$K-kernel.macho "$C/x910-ufs-root-$M.toml" $L $P/app14 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  else zsh $R/round.sh $P/$K-kernel.macho "$C/x910-ufs-root-$M.toml" $L $P/app14 "$A" 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220; fi
  echo "ROUND-$L-END $(date +%H:%M)"
done
echo NIGHT20-DONE
