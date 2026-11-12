#!/bin/zsh
# A test round on the X910 (iPadOS 27): seal KERNEL with MENU's test-entry args, validate with the addon of ADDONDIR (kernel.macho.gpuaddon
# + .trustcache) and the installed ADT, install kernel/addon/trust/menu over whatever the ESP holds now (its hashes are read first and
# used as --expect), boot the test entry with photos, pull the log, report fps and helper lines, then restore the use state.
# Usage: round.sh KERNEL.macho MENU.toml LABEL ADDONDIR [ADT]     (ADT defaults to the installed one, read back from the ESP)
set -u
KSRC=$1; MENU=$2; LABEL=$3; ADDON=$4; ADT=${5:-}
# gl2 (2026-11-07): the loader refuses an entry whose args exceed 1023 bytes ("returned: Bad Buffer Size") and stays in its menu, out of
# reach of adb: check every entry's args before anything is installed.
python3 -c "
import re,sys
bad=[len(a) for a in re.findall(r'^args = \"(.*)\"\$', open(sys.argv[1]).read(), re.M) if len(a.encode()) > 1023]
sys.exit('MENU-ARGS-TOO-LONG %s' % bad if bad else 0)" "$MENU" || exit 1
P=~/x910-build/27/x910-payload; ROOT="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}"; RD=$P/rounds
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" UNIXNU_UEFI="$ROOT/sources/uefi-sheng" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
S=~/x910-build/27/UniXNU-ipados27/scripts
W=$P/${LABEL}k; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset ${=PROBE_EXTRA:-} kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$MENU" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cd "$ROOT" || exit 1
# what the ESP holds now
python3 -c "
import sys;sys.path.insert(0,'tools');import x910_remote_adb as r
print(r.shell('mkdir -p /tmp/espro; mount -t vfat -o ro /dev/block/sda36 /tmp/espro && cd /tmp/espro/EFI/UniXNU && sha256sum unixnu.toml X910/kernel-ipados27.macho X910/kernel-ipados27.macho.adt X910/kernel-ipados27.macho.gpuaddon X910/kernel-ipados27.macho.trustcache; cd /; umount /tmp/espro', timeout=300))" > $W/esp-before.txt
e() {grep " $1\$" $W/esp-before.txt | cut -c1-64}
MENU_OLD=$(e unixnu.toml); KERNEL_OLD=$(e X910/kernel-ipados27.macho); ADT_OLD=$(e X910/kernel-ipados27.macho.adt); ADDON_OLD=$(e X910/kernel-ipados27.macho.gpuaddon); TRUST_OLD=$(e X910/kernel-ipados27.macho.trustcache)
[ -n "$MENU_OLD" ] && [ -n "$KERNEL_OLD" ] && [ -n "$ADT_OLD" ] || { echo ESP-READ-FAILED; cat $W/esp-before.txt; exit 1; }
if [ -z "$ADT" ]; then
  for c in $P/*/kernel.macho.adt; do [ "$(shasum -a 256 $c | cut -c1-64)" = "$ADT_OLD" ] && ADT=$c && break; done
fi
[ -n "$ADT" ] || { echo "no local copy of the installed ADT $ADT_OLD"; exit 1; }
cd $W; cp $ADT kernel.macho.adt; cp $P/adsp2/x910-data27.dbr .; cp $ADDON/kernel.macho.gpuaddon $ADDON/kernel.macho.trustcache .
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS || { echo RUN-ADT-FAILED; tail -3 run_adt.log; exit 1; }
echo "kernel $(shasum -a 256 kernel.macho | cut -c1-16) addon $(shasum -a 256 kernel.macho.gpuaddon | cut -c1-16) adt $(shasum -a 256 kernel.macho.adt | cut -c1-16) menu $(shasum -a 256 $MENU | cut -c1-16)"
cd "$ROOT"
R=artifacts/xnu-ipados27-x910-$LABEL; mkdir -p $R/kernel $R/addon $R/trust $R/adt
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho $W/kernel.macho --expect $KERNEL_OLD --record $R/kernel 2>&1 | grep -E '"status"|Error|differs|refus'
[ "$(shasum -a 256 $W/kernel.macho.adt | cut -c1-64)" = "$ADT_OLD" ] || python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.adt $W/kernel.macho.adt --expect $ADT_OLD --record $R/adt 2>&1 | grep -E '"status"|Error|differs|refus'
[ "$(shasum -a 256 $W/kernel.macho.gpuaddon | cut -c1-64)" = "$ADDON_OLD" ] || python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon $W/kernel.macho.gpuaddon --expect $ADDON_OLD --record $R/addon 2>&1 | grep -E '"status"|Error|differs|refus'
[ "$(shasum -a 256 $W/kernel.macho.trustcache | cut -c1-64)" = "$TRUST_OLD" ] || python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.trustcache $W/kernel.macho.trustcache --expect $TRUST_OLD --record $R/trust 2>&1 | grep -E '"status"|Error|differs|refus'
X910_MENU=$MENU python3 tools/update_ufs_config.py $MENU_OLD 2>&1 | grep -v '^\s*$' | tail -1
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} push $P/ufsprobe1/twrp-hashes.sh /tmp/twrp-hashes.sh >/dev/null
python3 -c "
import sys;sys.path.insert(0,'tools');import x910_remote_adb as r
print(r.shell('sh /tmp/twrp-hashes.sh', timeout=600))" > $R/hashes-before.txt
mkdir -p $R/photos; sh tools/x910_photo_loop.sh $LABEL ${PHOTOS_TOTAL:-840} ${PHOTOS_EVERY:-40} $R/photos > $R/photos.log 2>&1 &
python3 tools/run_x910_timed_boot27.py $W/kernel.macho $W/kernel.macho.adt $MENU $LABEL 2>&1 | tail -1 | cut -c1-160
python3 tools/x910_log27_pull.py $LABEL 2>&1 | tail -1
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} push $P/ufsprobe1/twrp-hashes.sh /tmp/twrp-hashes.sh >/dev/null
python3 -c "
import sys;sys.path.insert(0,'tools');import x910_remote_adb as r
print(r.shell('sh /tmp/twrp-hashes.sh', timeout=600))" > $R/hashes-after.txt
diff $R/hashes-before.txt $R/hashes-after.txt | grep '^>' | cut -c1-10
D=$(ls -d artifacts/ipados27-logs/$LABEL/untagged-* | head -1)
for tag in 'A files=' 'x910: owner apps union' '\[ddr\]' '\[dsi\]' '\[adsp\]' '\[adsp-step\]' '\[x910-batt\]' '\[wifi\]'; do grep -a -o "${tag}[^\\n]\{0,200\}" $D/latest.txt $D/slots.txt 2>/dev/null | tail -1 | cut -c1-240; done
python3 tools/x910_fps27.py $D | cut -c1-300
# fast1: SCAN=0 skips the Data-store scan for the helper's lines (with the remote server the report is read over Wi-Fi), SCRUB=0 the
# passphrase scrub (the owner allows it in local copies, memory x910-wifi-local-copies).
[ "${SCAN:-1}" = 0 ] || SCAN_MAX=400 python3 $RD/scan27_str.py X910HELPER 2>&1 | tail -400 | cut -c1-200
[ "${SCRUB:-1}" = 0 ] || python3 $RD/scrub27_psk.py --write 2>&1 | tail -3
zsh $RD/restore-use2.sh $W $MENU
echo ROUND-DONE
