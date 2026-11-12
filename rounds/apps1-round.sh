#!/bin/zsh
# apps1 round: seal the apps kernel (r16: apps union + addon count cap) with the v81 args, validate with the app1 addon (512 MiB loader),
# make room in the ESP, install, run, analyse, then restore the use state. Usage: apps1-round.sh <kernel.macho (unsealed)> <label>
set -u
KSRC=$1; LABEL=$2
P=~/x910-build/27/x910-payload; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"; RD=$P/rounds
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" UNIXNU_UEFI="$ROOT/sources/uefi-sheng" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
S=~/x910-build/27/UniXNU-ipados27/scripts
W=$P/${LABEL}k; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset kernel.macho > patch.log 2>&1)
M="$ROOT/config/x910-ufs-root-v81-ipados27-apps1.toml"
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$M" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp $P/srgb1/kernel.macho.adt .; cp $P/adsp2/x910-data27.dbr .; cp $P/app1/kernel.macho.gpuaddon $P/app1/kernel.macho.trustcache .
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS || { echo RUN-ADT-FAILED; tail -3 run_adt.log; exit 1; }
echo "kernel $(shasum -a 256 kernel.macho | cut -c1-16) addon $(shasum -a 256 kernel.macho.gpuaddon | cut -c1-16)"
cd "$ROOT" || exit 1
h() {shasum -a 256 "$1" | cut -c1-64}
R=artifacts/xnu-ipados27-x910-$LABEL; mkdir -p $R/kernel $R/addon $R/trust $R/loader $R/esp-cleanup
for pair in "kernel-stable.macho:artifacts/xnu-ufs-root-gpu-v4/kernel.macho" "kernel-stable.macho.adt:artifacts/xnu-ufs-root-gpu-v4/kernel.macho.adt"; do
  n=${pair%%:*}; l=${pair#*:}
  python3 tools/remove_x910_esp_file.py EFI/UniXNU/X910/$n --expect $(h "$l") --local "$l" --record $R/esp-cleanup/$n 2>&1 | grep -E '"status"|"df"|Error|refuse|nothing' | head -3
done
# the 512 MiB loader (artifacts/darwinboot-arm64e, apps2) replaces the installed one (same file name)
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/DarwinBootArm64e.efi artifacts/darwinboot-arm64e/DarwinBootArm64e.efi --expect ${LOADER_OLD:?} --record $R/loader 2>&1 | grep -E '"status"|Error|differs|refus'
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho $W/kernel.macho --expect ${KERNEL_OLD:?} --record $R/kernel 2>&1 | grep -E '"status"|Error|differs|refus'
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.gpuaddon $W/kernel.macho.gpuaddon --expect ${ADDON_OLD:?} --record $R/addon 2>&1 | grep -E '"status"|Error|differs|refus'
python3 tools/update_x910_esp_file.py EFI/UniXNU/X910/kernel-ipados27.macho.trustcache $W/kernel.macho.trustcache --expect ${TRUST_OLD:?} --record $R/trust 2>&1 | grep -E '"status"|Error|differs|refus'
X910_MENU=config/x910-ufs-root-v81-ipados27-apps1.toml python3 tools/update_ufs_config.py ${MENU_OLD:?} 2>&1 | grep -v '^\s*$' | tail -1
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} push $P/ufsprobe1/twrp-hashes.sh /tmp/twrp-hashes.sh >/dev/null
python3 -c "
import sys;sys.path.insert(0,'tools');import x910_remote_adb as r
print(r.shell('sh /tmp/twrp-hashes.sh', timeout=600))" > $R/hashes-before.txt
mkdir -p $R/photos; sh tools/x910_photo_loop.sh $LABEL 840 40 $R/photos > $R/photos.log 2>&1 &
python3 tools/run_x910_timed_boot27.py $W/kernel.macho $W/kernel.macho.adt config/x910-ufs-root-v81-ipados27-apps1.toml $LABEL 2>&1 | tail -1 | cut -c1-160
python3 tools/x910_log27_pull.py $LABEL 2>&1 | tail -1
adb -s ${X910_ADB_SERIAL:?set X910_ADB_SERIAL} push $P/ufsprobe1/twrp-hashes.sh /tmp/twrp-hashes.sh >/dev/null
python3 -c "
import sys;sys.path.insert(0,'tools');import x910_remote_adb as r
print(r.shell('sh /tmp/twrp-hashes.sh', timeout=600))" > $R/hashes-after.txt
diff $R/hashes-before.txt $R/hashes-after.txt | grep '^>' | cut -c1-10
D=$(ls -d artifacts/ipados27-logs/$LABEL/untagged-* | head -1)
grep -a -o 'A files=[^|]\{0,160\}' $D/latest.txt | tail -1; grep -a -o 'x910: owner apps union[^\n]\{0,60\}' $D/latest.txt | tail -1
python3 tools/x910_fps27.py $D | cut -c1-300
python3 $RD/scan27_str.py X910HELPER 2>&1 | tail -40 | cut -c1-200
python3 $RD/scrub27_psk.py --write 2>&1 | tail -3
zsh $RD/restore-use2.sh $W config/x910-ufs-root-v81-ipados27-apps1.toml
echo APPS1-DONE
