#!/bin/zsh
# Day chain 21: after night20 (amp1, bl7), if bl7 shows CoreBrightness driving the backlight (more L requests than the helper's two),
# stage use5 = r27 + v96 + app13 + the bl7 ADT and validate it with a 30-min round (use5d). No approval here: the touch question
# (ui3/bks: synthetic touches dead with the service) is decided by hand from the photos.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"
until /usr/bin/grep -l NIGHT20-DONE /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/*.output >/dev/null 2>&1; do sleep 30; done
S=$(ls -td "$ROOT"/artifacts/ipados27-logs/bl7/untagged-* 2>/dev/null | head -1)
req=$(/usr/bin/grep -h '^L st' "$S/slots.txt" 2>/dev/null | tail -1 | sed -n 's/.*req=\([0-9]*\).*/\1/p'); echo "bl7 L req=$req"
if [ -z "$req" ] || [ "$req" -le 2 ]; then echo "USE5D-SKIPPED (CoreBrightness still silent: req=$req)"; exit 0; fi
rm -rf $P/use5k; zsh $R/promote-use5.sh $P/r27-kernel.macho $P/app13 ~/x910-build/27/x910-payload-bl7/kernel.macho.adt 2>&1 | tail -1
tail -1 $P/use5k/run_adt.log | grep -q PASS || { echo USE5-STAGE-FAILED; exit 1; }
for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
echo "=== ROUND use5d $(date +%H:%M)"
zsh $R/round.sh $P/r27-kernel.macho "$C/x910-ufs-root-v96-ipados27-use5.toml" use5d $P/app13 ~/x910-build/27/x910-payload-bl7/kernel.macho.adt 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
echo "ROUND-use5d-END $(date +%H:%M)"
echo NIGHT21-DONE
