#!/bin/zsh
# Night chain 3: after bl2, with kernel r22: adsp8 (segments before PAS), adsp9 (page walk), clk1 (measured core clocks + DDR vote).
P=~/x910-build/27/x910-payload; C="/Volumes/DATA/Proyectos/x910/iPad OS/config"; R=$P/rounds
N2=/private/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/tasks/bv6rh2jmu.output
until /usr/bin/grep -q ROUND-bl2-END $N2 2>/dev/null; do sleep 30; done
for spec in "adsp8 v90-ipados27-adsp8" "adsp9 v91-ipados27-adsp9" "clk1 v92-ipados27-clk1"; do
  set -- ${=spec}; L=$1; M=$2
  for i in {1..40}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | /usr/bin/grep -q . && break; sleep 15; done
  echo "=== ROUND $L $(date +%H:%M)"
  zsh $R/round.sh $P/r22-kernel.macho "$C/x910-ufs-root-$M.toml" $L $P/app7 2>&1 | /usr/bin/grep -v 'wifi-reg' | cut -c1-220
  echo "ROUND-$L-END $(date +%H:%M)"
done
echo NIGHT3-DONE
