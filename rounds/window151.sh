#!/bin/zsh
# window151: ram3 = 12 GiB window + vm_compression_limit=1048576 (4 GiB compressor VA), menu v174 (ram2 at 12 GiB panicked in kmem_range_init: kmem_ptr_range_0 did not fit the kernel_map hole) ; was window143: ram2 = 12 GiB window across the UEFI's "High RBIN Reserved" (plain DDR between the two free runs): loader q3 (ram2 span,
# 16 GiB parser bound; falls back to the 7.5 GiB largest run), ADT bl13 (darwinboot-memory-size 0x300000000), r65, menu v170, addon
# use21a. Checks: hw.memsize, free memory at idle, opens, Safari on YouTube, GD. Restores use21.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
connect() { HOST=""; for i in {1..90}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
ADT=$HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt
for LBL in ${=LABELS:-ram3}; do
  L=$R/remote-$LBL.log; mkdir -p $R/prof/$LBL; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
  twrp || { echo NO-TWRP; exit 1; }
  MENU="$C/x910-ufs-root-v174-ipados27-ram3test.toml"
  K=$P/r65-kernel.macho; A=$P/${ADDON:-use21a}
  echo "START $(date +%H:%M:%S)" >> $L
  (cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=150 PHOTOS_EVERY=5 zsh round.sh $K "$MENU" $LBL $A $ADT > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
  connect || { wait; echo "$LBL-NOREMOTE"; continue; }
  rem "waitready 400"; sleep 5
  rem "sysctl hw.memsize"; rem "sysctl hw.physmem"; rem "sysctl hw.activecpu"; rem "mem 1"
  rem "homebutton"; sleep 6; shot home
  for app in com.apple.Preferences com.apple.mobileslideshow com.apple.AppStore com.apple.mobilenotes; do rem "open-fbs $app"; sleep 4; rem "homebutton"; sleep 3; done
  rem "mem 1"
  rem "open-url https://m.youtube.com"; sleep 30; shot safari; rem "mem 1"; rem "homebutton"; sleep 4
  rem "open-fbs com.robtop.geometryjump"; sleep 20; shot gd; rem "mem 1"; rem "homebutton"; sleep 4
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
  wait
  echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
done
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW151-DONE
