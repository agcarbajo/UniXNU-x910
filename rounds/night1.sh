#!/bin/zsh
# Night chain 2026-11-06: once kernel r19 and addon app6 exist, run bl1 (brightness + helper), ddr4 (full DDR vote) and adsp7 (ADSP boot),
# each a 5-min round that restores use4 afterwards. Prints ROUND-<LABEL>-END after each.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until [ -f $P/r19-kernel.macho ] && [ -f $P/app7/kernel.macho.gpuaddon ]; do sleep 30; done
echo "inputs ready $(date +%H:%M)"
for spec in "bl1 v86-ipados27-bl1" "ddr4 v88-ipados27-ddr4" "adsp7 v87-ipados27-adsp7"; do
  set -- ${=spec}; L=$1; M=$2
  echo "=== ROUND $L $(date +%H:%M)"
  zsh $R/round.sh $P/r19-kernel.macho "$C/x910-ufs-root-$M.toml" $L $P/app7 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$L-END $(date +%H:%M)"
  # wait for TWRP (adb) before the next round
  for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
done
echo NIGHT1-DONE
