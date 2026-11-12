#!/bin/zsh
# use13: kernel r49 (use12 + x910-apps=2: the owner's apps over /System/Library/CoreServices, widgets back) sealed with the v140 args (v129 with x910-apps=2) (use9 + sheng-gpu-dcvs=3 + x910-backlight=1), ADT bl8 (CoreBrightness out of VM mode needs it), addon use10a (use9a files + CA_MAIN_DISPLAY_ORIENTATION=1 on backboardd + etc/x910/orientation 4 held by the helper). Was: (
# files: new helper, Speaker HAL plug-in, dasd placeholder, apps, logo, ADSP firmware; no test script), use4f's ADT and Data seed.
# restore-use2.sh prefers it once use9k/APPROVED exists (written after a verified boot). Usage: make-use9.sh KERNEL
set -u
KSRC=$1; P=~/x910-build/27/x910-payload; W=$P/use13k; S=~/x910-build/27/UniXNU-ipados27/scripts
M="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config/x910-ufs-root-v140-ipados27-use13.toml"
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
rm -rf $W; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$M" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp $P/bl8k/kernel.macho.adt $P/use4fk/x910-data27.dbr . && cp $P/use12a/kernel.macho.gpuaddon $P/use12a/kernel.macho.trustcache .
unset DEVELOPER_DIR
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE13-READY $(shasum -a 256 kernel.macho | cut -c1-16)" || { echo USE13-RUN-ADT-FAILED; tail -3 run_adt.log; }
