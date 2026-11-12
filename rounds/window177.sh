#!/bin/zsh
# window177: rot17 = rot16 with kernel r80 and menu v179 (x910-locationd=1: sheng-lite keeps locationd enabled): does locationd run,
# does CoreMotion take the virtual accelerometer, and does the system stay responsive (no XPC wait cycle)? Was window175: rot16 = rot15 + locationd restarted (killproc) once the virtual accelerometer exists, its log captured (oslogbg):
# in rot15 the event system opened the service and took 800 events, but CMMotionManager said no accelerometer. Was window174: rot15 = native rotation prototype: kernel r79, addon rot11a (helper gest24: `hidaccel` = a user-space HID virtual service
# looking like an iPad accelerometer (0xff00/3) fed with the SSC samples in G; `cmaccel` = CMMotionManager in a child). Does locationd
# pick the service up (properties asked, events) and does CoreMotion deliver accelerometer data? Menu v177, ADT bl12r.
# window172: rot14 = rot13 with kernel r79 (QRTR RESUME_TX from the receiving port to the sender, as Linux): in rot13 the sensors
# service 0x190 came up (rails on), the accelerometer was found and streamed g = -0.37 0.37 9.74, but only 5 reports arrived.
# window171: rot13 = rot12 with kernel r78 (ldob1 1800 mV and ldob16 3000 mV voted on through RPMh before the sensors attach, the
# limits read in TWRP from Samsung's own regulators; rot12: the SPMI reads failed, nothing was voted).
# window170: rot12 = rot11 with kernel r77 (before the sensors attach: PM8550B L1B/L16B read through SPMI and, when off with a
# setpoint in range, voted on at that setpoint through RPMh; IODeviceTree:/chosen x910-sensor-rails). rot11: calls ~0.19 ms each but
# the sensors PD still died ("SNS_SEE_I_0 exceeded processing time") right after loading its registry.
# window169: rot11 = rot10 with kernel r76 (the invoke wait woken by the answer instead of IOSleep(1) polling; x910-fastrpc-stats
# [14] last wait us, [15] invokes) and addon rot11a (shim logs each call's us): in rot10b the registry was no longer rebuilt but
# reading it (~140 files) still made SNS_SEE_I_0 exceed its processing time.
# window168: rot10 = rot9 with addon rot11a: hexagonrpcd reports, for each /vendor/etc/sensors/config file, the time sns_reg_config
# recorded for it (0 for everything else): the DSP re-parsed every config at each boot because the times differed, and the rebuild
# through the bridge made the thread manager kill SNS_SEE_P_1 ("sns_thread_manager.c:471 ... exceeded processing time").
# window167: rot9 = rot8 with kernel r75 (whole PFR failure reason in x910-servloc-text: in rot8 the sensors process reported
# "EF:sensor_process:0x4:UTIMER_CLIENT_4:0x10000029:sns_thread_..." after rebuilding its registry) and addon rot11a (hexagonrpcd logs
# every fopen/opendir/stat and reports one fixed file time, 2020-09-13, as the Ubuntu port normalised dates). No snapshot tests.
# window166: rot8 = rot7 with kernel r74 (r73 + locator answers tms/servreg for adsp root/sensor/audio and cdsp root, as the
# device's pd-mapper files say; r73 if r74 failed). r73 (r72 + the service locator's requests logged on IODeviceTree:/chosen x910-servloc-text:
# [msgid answered TLV1|TLV2]): in rot7 the registry was rebuilt (88 files) but service 0x190 never came, and the locator left 1 of 7
# requests unanswered (a 14-char name starting with s).
# window165: rot7 = rot6 with addon rot11a: hexagonrpcd also fetches large (>256 B) input buffers with adsp_listener get_in_bufs2 (msg 5);
# in rot6 the DSP rebuilt its registry through our writes (temp.json -> registry/sns_direct_channel) until a large fwrite stopped hexagonrpcd.
# window164: rot6 = rot5 with addon rot11a: hexagonrpcd with write access to the sensors registry only (persist/sensors/registry/* ->
# /private/var/ngpu/hexfs/sensors/*: fopen w/a/+, fwrite 5, ftell 8, fsync 23, fremove 24, ftrunc 32, frename 33) because in rot5 the DSP
# kept rebuilding its registry (1020 refused temp.json opens) and service 0x190 never came; helper gest21 (snapctx context displayable).
# Waits up to 4 min for 0x190, then ssc / autorot / snapctx. Kernel r72, menu v177, ADT bl12r. Was window163: rot5 (see below).
# window163: rot5 = rotation step R3: kernel r72 (r71 + QRTR client port 0x4910 for the sensors' QMI service 0x190 + kern.x910_ssc, stats
# x910-ssc-stats) and addon rot11a (hexagonrpcd patched: keeps serving after an unknown interface, registry/../sns_reg_version mapped; helper gest20: ssc / autorot = libssc's protocol in the helper; hexagonrpcd; HexagonFS). Starts
# hexagonrpcd as rot4, waits for service 0x190 (x910-qrtr-stats [14]), then `ssc 20 25 accel` (SUID lookup, stream enable, samples) and
# `autorot 40` (gravity -> BKS device orientation). Also runs snapctx 12 (helper gest20: a red solid + green IOSurface box in the helper's own remote CAContext during a snaptest: which contents does a render-server snapshot keep?). Menu v177, ADT bl12r. Was window162: rot4.
set -u
P=~/x910-build/27/x910-payload; R=$P/rounds; C="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config"
shot() { (cd "/Users/agcar/Documents/PS4 Camera" && .venv/bin/python obs_shot.py "$O/$1.png" >/dev/null 2>&1) }
rem() { python3 $R/x910_remote.py --host "$HOST" "$@" >> $L 2>&1 }
twrp() { for i in {1..80}; do adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} shell getprop ro.twrp.version 2>/dev/null | grep -q . && return 0; sleep 15; done; return 1; }
LBL=rot17; L=$R/remote-$LBL.log; O=${X910_ROOT:-/tmp}/artifacts/$LBL-shots; mkdir -p $O; : > $L
connect() { HOST=""; for i in {1..60}; do sleep 10; grep -q "ROUND-DONE\|RESTORE-DONE" $R/round-$LBL.log 2>/dev/null && break; out=$(python3 $R/x910_remote.py ip 2>&1) && { HOST=$(echo "$out" | head -1 | awk '{print $2}'); echo "CONNECTED $HOST $(date +%H:%M:%S)" >> $L; return 0; }; done; echo NO-REMOTE >> $L; return 1; }
n=0; until [ -f $P/rot11a/wifi-addon.json ] || [ $n -ge 90 ]; do sleep 10; n=$((n+1)); done; [ -f $P/rot11a/wifi-addon.json ] || { echo NO-ADDON-rot11a; exit 1; }
n=0; until grep -q "BUILD-r80-OK\|BUILD-r80-FAILED" $R/build-r80.out 2>/dev/null || [ $n -ge 120 ]; do sleep 10; n=$((n+1)); done; grep -q "BUILD-r80-OK" $R/build-r80.out || { echo NO-R80; exit 1; }
K=$P/r80-kernel.macho; echo "KERNEL $K" >> $L
twrp || { echo NO-TWRP; exit 1; }
MENU="$C/x910-ufs-root-v179-ipados27-loc1.toml"
echo "START $(date +%H:%M:%S)" >> $L
(cd $R && PROBE_EXTRA=--no-bars SCAN=0 SCRUB=0 PHOTOS_TOTAL=60 PHOTOS_EVERY=30 zsh round.sh $K "$MENU" $LBL $P/rot11a $HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt > $R/round-$LBL.log 2>&1; echo "$LBL-ROUND-DONE $(date +%H:%M)") &
if connect; then
  rem "waitready 400"; sleep 5; rem "homebutton"; shot home; rem "alive locationd"
  for k in {1..20}; do rem "ioprop /chosen x910-fastrpc-stats"; tail -1 $L | sed -n 's/.*ints \([0-9 -]*\) |.*/\1/p' | awk '{exit !($1==6)}' && break; sleep 10; done
  rem "runbg /private/var/mobile/Library/Logs/x910-rpcd.log /usr/libexec/hexagonrpcd -f /dev/null -d adsp -s -R /private/var/ngpu/hexfs"
  for k in {1..20}; do sleep 8; rem "ioprop /chosen x910-qrtr-text"; tail -1 $L | grep -q "190:" && break; done
  rem "alive locationd"; rem "cmaccel 4"
  rem "hidaccel 150"; sleep 6
  rem "killproc locationd"; sleep 10
  rem "cmaccel 10"
  sleep 15; rem "cmaccel 6"
  rem "filetail /private/var/mobile/Library/Logs/x910-hidaccel.log 2500"
  rem "alive locationd"; rem "open-fbs com.apple.Preferences"; sleep 8; shot settings; rem "homebutton"; sleep 3; shot home2; rem "mem 12"
  rem --out $R/remote-$LBL-hidaccel.log "cat /private/var/mobile/Library/Logs/x910-hidaccel.log"
  rem --out $R/remote-$LBL-helper.out "cat /private/var/mobile/Library/Logs/x910-helper.out"
  echo "SHOTS-DONE $(date +%H:%M:%S)" >> $L
  rem "reboot"
fi
wait
echo "$LBL-DONE $(date +%H:%M)"; grep -a -E 'restoring|RESTORE-DONE|ROUND-DONE|FAILED|TOO-LONG' $R/round-$LBL.log
twrp || { echo NO-TWRP; exit 1; }
echo WINDOW177-DONE
