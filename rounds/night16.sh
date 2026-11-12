#!/bin/zsh
# Night chain 16: after night15 (bl6b) and addon app13: stage use5 = r27 + v96 (use4 + x910-backlight=1) + app13 (helper: Safari tweak at
# every boot), validate it with a full 30-min round (use5c), approve when the log holds >= 800 slots, then install it as the default.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
until /usr/bin/grep -l NIGHT15-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1 && [ -f $P/app13/wifi-addon.json ]; do sleep 30; done
rm -rf $P/use5k; zsh $R/promote-use5.sh $P/r27-kernel.macho $P/app13 2>&1 | tail -1
tail -1 $P/use5k/run_adt.log | grep -q PASS || { echo USE5-STAGE-FAILED; exit 1; }
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND use5c $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v96-ipados27-use5.toml" use5c $P/app13 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-use5c-END $(date +%H:%M)"
S=$(ls -td "$ROOT"/artifacts/ipados27-logs/use5c/untagged-* 2>/dev/null | head -1)
n=$(/usr/bin/grep -c '#slot' "$S/slots.txt" 2>/dev/null || echo 0); echo "use5c slots=$n"
if [ "$n" -ge 800 ]; then
  touch $P/use5k/APPROVED; echo USE5-APPROVED
  for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  cd "$ROOT" && zsh $R/restore-use2.sh $P/use4k "$C/x910-ufs-root-v84-ipados27-use4.toml" 2>&1 | tail -4
else echo "USE5-NOT-APPROVED slots=$n"; fi
echo NIGHT16-DONE
