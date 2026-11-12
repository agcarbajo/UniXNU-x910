#!/bin/zsh
# window197 (2026-11-11): iris2 = the kernel's H.264 decode service (package/X910Iris.cpp stage 2, x910-iris=4): test menu v189, kernel
# $KERNEL (r98), addon $ADDON (iris2a: helper with `irisdec`, fw/ with the firmware and the X9AU test streams). Once the service is up
# (/chosen x910-iris-dec [0] = 1): irisdec of the 1080p60 stream (300 access units; picture 30 dumped as NV12 and pulled to
# prof/LBL/frame30.nv12 -> PNG), again (a second session after a close), then the 4K one; firmware debug text, top, reboot.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
dead() { tail -1 $L | grep -q "TimeoutError\|refused\|No route" && { echo "REMOTE-DEAD $(date +%H:%M:%S)" >> $L; shot dead-$(date +%H%M%S); return 0; }; return 1; }
for LBL in ${=LABELS:-iris2a}; do
  L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O $R/prof/$LBL; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  FREE=$(df -m /System/Volumes/Data | tail -1 | awk '{print $4}'); [ "${FREE:-0}" -ge 3000 ] || { echo "DISK-LOW $FREE MB"; exit 1; }
  K=${KERNEL:-$P/r100-kernel.macho}; A=${ADDON:-$P/iris3b}; MENU=${MENU:-$C/x910-ufs-root-v190-ipados27-iris2s.toml}
  echo "START $(date +%H:%M:%S) $LBL kernel $K menu $MENU addon $A" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $A $HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  if connect; then
    rem "waitready 150"
    if dead; then
      # No Home screen: what the system is doing (the remote itself still answers), then the rescue port.
      echo "NO-UI" >> $L; sleep 8
      rem "ioprop /chosen x910-iris-dec"; rem "ioprop /chosen x910-iris"; rem "top 5 14"
      rem "sshot SpringBoard 3 20 /private/var/mobile/Library/Logs/sb.sshot"; rem --out $R/prof/$LBL/sb.sshot "cat /private/var/mobile/Library/Logs/sb.sshot"
      rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} 0 30"; rem --out $R/prof/$LBL/frame30.nv12 "cat /private/var/mobile/Library/Logs/iris-frame.nv12"
      rem "ioprop /chosen x910-iris-dec"; rem "ioprop /chosen x910-iris-dbg"
      rem "reboot"; sleep 15; python3 $R/x910_rescue.py "$HOST" >> $L 2>&1
    else
      sleep 5; rem "homebutton"; sleep 3; shot home
      for k in {1..14}; do
        rem "ioprop /chosen x910-iris-dec"; dead && break
        S=$(tail -1 $L | sed -n 's/.*ints *\(-*[0-9]*\).*/\1/p'); echo "SERVICE '$S' $(date +%H:%M:%S)" >> $L
        case "$S" in 1|-*) break;; esac
        sleep 10
      done
      if ! dead; then
        rem "ioprop /chosen x910-iris"; rem "ioprop /chosen x910-iris-text"
        # Steps of growing reach, so a freeze names its step: open + close only, 4 access units, then the whole stream.
        rem "filetail /private/var/mobile/Library/Logs/irisdec.log 40"   # the diary of the last boot's irisdec runs (survives a freeze)
        rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} -1"; dead || rem "ioprop /chosen x910-iris-dec"
        dead || { rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} ${UNITS:-2} -1 400"; }; dead || { rem "filetail /private/var/mobile/Library/Logs/irisdec.log 30"; rem "ioprop /chosen x910-iris-dbg"; }
        dead || { rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} 12 -1 200"; }; dead || { rem "filetail /private/var/mobile/Library/Logs/irisdec.log 30"; }
        dead || rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} 0 30"; dead || rem --out $R/prof/$LBL/frame30.nv12 "cat /private/var/mobile/Library/Logs/iris-frame.nv12"
        dead || { rem "ioprop /chosen x910-iris-dec"; rem "ioprop /chosen x910-iris-dbg"; rem "irisdec /private/var/ngpu/fw/${STREAM1:-t1080.x9au} 0 -1"; }
        dead || { rem "irisdec /private/var/ngpu/fw/${STREAM2:-t2160.x9au} 0 20"; }
        dead || { rem --out $R/prof/$LBL/frame4k.nv12 "cat /private/var/mobile/Library/Logs/iris-frame.nv12"; rem "ioprop /chosen x910-iris-dec"; rem "ioprop /chosen x910-iris"; rem "ioprop /chosen x910-iris-dbg"; rem "top 5 12"; shot end; }
        dead || { for c in ${=EXTRA_CMDS:-}; do rem "${c//+/ }"; done; rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"; echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L; rem "reboot"; }
      fi
    fi
  fi
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
  grep -a -E 'irisdec|SERVICE|DEAD' $L | cut -c1-700 | tail -8
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW197-DONE
