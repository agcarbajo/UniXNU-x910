#!/bin/zsh
# window188: fp5 = r87 (fptrace fixed: exact fairplayd.A2, first two processes, 250 lines each). Was window187: fp4 = r86 (r85 + fptrace: kernel-log trace of fairplayd syscalls/Mach traps). Was window186: fp3 = r85 (r84 + hv_vmm_present 0 for fairplayd.A2/adid/fairplaydeviceidentityd + exit trace of fairplayd.A2/adid), addon fp3a (helper gest31: objcls, anisette).
# Was window185: fp2 = fp1 with kernel r84 (r83 + AppleKeyStoreState 5454637 software key wrap); adid + fairplayd.A2 enabled by fp1.
# Was window184: fp1 = Apple services baseline + genuine FairPlayIOKit. Kernel r83 = r82 + com.apple.driver.FairPlayIOKit (Apple's kext from the
# 24A446 kernelcache, prelinked with a reviewed kmem_free anchor) + AppleKeyStoreState 5454637 (software key wrap). Menu v180 args (use26),
# ADT bl13id (bl13 with the locally generated serial X910-LOCAL instead of the owner's real one), addon fp1a (use27a + helper gest30 probes).
# Checks: kext matched, keychain write/read, launchd disabled jobs, daemons alive, MobileGestalt, anonymous HTTPS to Apple's public bags.
# Enables adid + fairplayd.A2 for the next boot (fp2). Restores the use state (use26) at the end.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=${FP_LABEL:-fp5}; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v180-ipados27-use24.toml"
echo "START $(date +%H:%M:%S) battery $(adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell cat /sys/class/power_supply/battery/capacity 2>/dev/null)" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=30 PHOTOS_EVERY=20 zsh round.sh $P/${FP_KERNEL:-r87}-kernel.macho "$MENU" $LBL $P/${FP_ADDON:-fp3a} $P/bl13id/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 5; rem "homebutton"; sleep 3; shot home
  rem "ioclass com_apple_driver_FairPlayIOKit"; rem "ioclass AppleKeyStore"; rem "ioopen com_apple_driver_FairPlayIOKit 0"; rem "ioopen AppleKeyStore 0"
  rem "kctest read"; rem "sysctl kern.hv_vmm_present"; rem "alive fairplayd.A2"; sleep 5; rem "alive fairplayd.A2"
  rem "jobs"
  for d in securityd keybagd akd accountsd amsaccountsd appleaccountd adid fairplayd.A2 fairplaydeviceid mobileactivation identityservices apsd cloudd nsurlsessiond trustd itunesstored appstored storekitd itunescloudd medialibraryd mediaremoted mediaplaybackd audiomxd musicd; do rem "alive $d"; done
  rem "mg ProductType DeviceClassNumber BuildVersion HWModelStr RegionInfo SerialNumber UniqueDeviceID UniqueChipID ShouldHactivate"
  rem "https https://bag.itunes.apple.com/bag.xml"; rem "https https://init.itunes.apple.com/bag.xml?ix=6"; rem "https https://gsa.apple.com/grandslam/GsService2/lookup"
  rem "lsdir /private/var/mobile/Library/Logs/CrashReporter"; rem "lsdir /private/var/Keychains"; rem "lsdir /private/var/containers/Shared/SystemGroup"
  if [ "${FP_ENABLE:-0}" = 1 ]; then rem "enablejob com.apple.adid"; rem "enablejob com.apple.fairplayd.A2"; rem "jobs fairplay"; rem "jobs adid"; fi
  rem "open-fbs com.apple.Preferences"; sleep 8; shot settings; rem "homebutton"; sleep 3
  rem "open-fbs com.apple.Music"; sleep 20; shot music; rem "alive Music"; rem "alive fairplayd.A2"; rem "alive adid"; rem "alive itunescloudd"; rem "alive musicd"; sleep 25; shot music2; rem "homebutton"; sleep 3
  rem "lsdir /private/var/mobile/Library/Logs/CrashReporter fairplay"; rem "lsdir /private/var/mobile/Library/Logs/CrashReporter adid"; rem "lsdir /private/var/mobile/Library/Logs/CrashReporter securityd"; rem "lsdir /private/var/mobile/Library/Logs/CrashReporter akd"; rem "lsdir /private/var/mobile/Library/Logs/CrashReporter Music"
  rem "kctest read"; rem "https https://bag.itunes.apple.com/bag.xml"; rem "alive fairplayd.A2"
  rem "objcls AuthKit Anisette"; rem "anisette"; rem "alive adid"; rem "alive fairplayd.A2"
  rem "open-fbs com.apple.Music"; sleep 25; shot music3; rem "alive fairplayd.A2"; rem "homebutton"; sleep 2
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW188-DONE
