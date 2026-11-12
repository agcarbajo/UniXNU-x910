#!/bin/zsh
# Window 2b: addon app25 (use addon: app16 + dasd placeholder + helper with the Files import + the owner's mp3 in etc/x910/files),
# then after window1: files1 = r34 + v107 (use6: use4 + x910-audio=1, ping 1800, ~30 min for the owner) + app25, then log1.
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
until /usr/bin/grep -q 'ADDON-app24' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/b8tj8h1un.output 2>/dev/null; do sleep 15; done
cd $P && export PATH=~/x910-build/27/bin27:~/x910-build/27/bin:$PATH
python3 make-x910-wifi-addon27.py /Volumes/DATA/Codex/X910-iPadOS27/ipsw/24A446/043-68950-668.dmg files-user metal1/kernel.macho.gpuaddon metal1/kernel.macho.trustcache app25 apps app1-apps etc/x910 files-etc fw adsp1/fwdir audio audio1-stage progressui logo1/stage > rounds/addon-app25.log 2>&1; echo "ADDON-app25 rc=$?"
until /usr/bin/grep -q 'WINDOW1-DONE' /private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bcz6y8s8r.output 2>/dev/null; do sleep 20; done
for L in files1:r34:v107:app25:2100:60 log1:r32:v109:app23:900:40; do
  N=${L%%:*}; r=${L#*:}; K=${r%%:*}; r=${r#*:}; V=${r%%:*}; r=${r#*:}; AD=${r%%:*}; r=${r#*:}; PT=${r%%:*}; PE=${r#*:}
  M="$C/x910-ufs-root-$V-ipados27-$N.toml"; [ $N = files1 ] && M="$C/x910-ufs-root-v107-ipados27-use6.toml"
  [ -f $P/$AD/wifi-addon.json ] || { echo "$N-ADDON-MISSING"; continue; }
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  PHOTOS_TOTAL=$PT PHOTOS_EVERY=$PE zsh $R/round.sh $P/$K-kernel.macho "$M" $N $P/$AD 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-300
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo WINDOW2-DONE
