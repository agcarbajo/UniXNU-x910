#!/bin/zsh
# Window 3 (owner present): files1 = r34 + v110 (use6 + log-sys, ping 1800) + app25 (mp3 into Files, dasd placeholder), then log1;
# prints WINDOW2-DONE (night26c waits for it in the same output file).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
for L in files1:r34:v110:app25:2100:30 log1:r32:v109:app23:900:40; do
  N=${L%%:*}; r=${L#*:}; K=${r%%:*}; r=${r#*:}; V=${r%%:*}; r=${r#*:}; AD=${r%%:*}; r=${r#*:}; PT=${r%%:*}; PE=${r#*:}
  for i in {1..60}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $N $(date +%H:%M)"
  PHOTOS_TOTAL=$PT PHOTOS_EVERY=$PE zsh $R/round.sh $P/$K-kernel.macho "$C/x910-ufs-root-$V-ipados27-$N.toml" $N $P/$AD 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-300
  echo "ROUND-$N-END $(date +%H:%M)"
done
echo WINDOW2-DONE
