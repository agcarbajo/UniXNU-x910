#!/bin/zsh
# Night chain 13: after night12 (bl6), the use5 validation with r27: a full 30-min round of the use5 menu itself; approved (APPROVED)
# when its log holds >= 800 slots, then restore-use2.sh installs use5 as the default. Otherwise use4 stays.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
N12=$(ls -t /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output | head -40)
until /usr/bin/grep -l NIGHT12-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1; do sleep 30; done
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND use5b $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v94-ipados27-use5.toml" use5b $P/app12 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-use5b-END $(date +%H:%M)"
S=$(ls -td "$ROOT"/artifacts/ipados27-logs/use5b/untagged-* 2>/dev/null | head -1)
n=$(/usr/bin/grep -c '#slot' "$S/slots.txt" 2>/dev/null || echo 0); echo "use5b slots=$n"
if [ "$n" -ge 800 ]; then
  touch $P/use5k/APPROVED; echo USE5-APPROVED
  cd "$ROOT" && zsh $R/restore-use2.sh $P/use4k "$C/x910-ufs-root-v84-ipados27-use4.toml" 2>&1 | tail -4
else echo "USE5-NOT-APPROVED slots=$n"; fi
echo NIGHT13-DONE
