#!/bin/zsh
# Night chain 10: after bl5, if its log shows a full boot (>= 200 log slots with kernel r28), approve use5 and run the use5 round itself
# (r28 + v94 + app12, the owner's 30-min default); round.sh's restore then installs use5 (APPROVED) and the tablet ends in TWRP.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
N9=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bl3l1loq3.output
until /usr/bin/grep -q ROUND-bl5-END $N9 2>/dev/null; do sleep 30; done
S=$(ls -td "$ROOT"/artifacts/ipados27-logs/bl5/untagged-* 2>/dev/null | head -1)
n=$(/usr/bin/grep -c '#slot' "$S/slots.txt" 2>/dev/null || echo 0)
echo "bl5 slots=$n"
if [ "$n" -lt 200 ]; then echo "USE5-NOT-APPROVED (bl5 slots $n)"; exit 0; fi
touch $P/use5k/APPROVED; echo USE5-APPROVED
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND use5 $(date +%H:%M)"
zsh $R/round.sh $P/r28-kernel.macho "$C/x910-ufs-root-v94-ipados27-use5.toml" use5 $P/app12 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-use5-END $(date +%H:%M)"
echo NIGHT10-DONE
