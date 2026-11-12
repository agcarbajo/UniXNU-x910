#!/bin/zsh
# window198 (2026-11-11): read what the last boot left on Data and run a few helper commands; no decode. Boots kernel $KERNEL (r99) with
# menu v190 and addon $ADDON (iris3b), then: the irisdec diary (Library/Logs/irisdec.log), CMDS (helper commands, `+` for spaces,
# space-separated), reboot. Used after a freeze, whose own boot cannot report.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
LBL=${LABELS:-read1}; L=$R/remote-$LBL.log; : > $L
twrp || { echo NO-TWRP; exit 1; }
K=${KERNEL:-$P/r99-kernel.macho}; A=${ADDON:-$P/iris3b}; MENU=${MENU:-$C/x910-ufs-root-v190-ipados27-iris2s.toml}
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=10 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "filetail /private/var/mobile/Library/Logs/irisdec.log 80"
  for c in ${=CMDS:-}; do rem "${c//+/ }"; done
  rem "reboot"
fi
wait
grep -a -v '^host' $L | cut -c1-3000 | tail -30
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW198-DONE
