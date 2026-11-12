#!/bin/zsh
# use21 (2026-11-09 night): kernel r65 (r64 apps4: one /Applications view with the staged system apps and Geometry Dash; sigp1 CPU start fix) sealed with the v169 args (x910-apps=4; loader q2: quiet boot, no colour marks), entry probe without colour bars, ADT bl12r, addon ${USE21_ADDON:-use21a} (use20a + helper gest5). Usage: make-use21.sh KERNEL
# Was: use20 (2026-11-09 night): kernel r63 (r62 + native 4K bootstrap page-table pool of 40 pages: windows up to 16 GiB) sealed with the v165 args (= v162; loader ram1), ADT bl12r (7.5 GiB window), addon ${USE21_ADDON:-use21a} (plugin gl56: bridge 0046 linked functions with constants = RenderBox icon glyphs). Usage: make-use20.sh KERNEL
# Was: use18 (2026-11-09 night): use17 with addon use18a (plugin gl52: translator 0039-0044 levers on in backboardd; perf42 animation time lost 44 % -> 32 %). Was: use17: kernel r58 sealed with the v156 entry-4 args (as use16), ADT ${USE17_ADT:-bl11} (bl9 + /defaults kern.vm_compressor=2: no swap, no freezer), addon use18a (2026-11-09 plugin: surface twin + slim GMEM + translator 0034-0038; helper apps6 with vm.freeze_enabled=0; Geometry Dash without its 60 cap). Usage: make-use17.sh KERNEL
# files: new helper, Speaker HAL plug-in, dasd placeholder, apps, logo, ADSP firmware; no test script), use4f's ADT and Data seed.
# restore-use2.sh prefers it once use9k/APPROVED exists (written after a verified boot). Usage: make-use9.sh KERNEL
set -u
KSRC=$1; P=~/x910-build/27/x910-payload; W=$P/use21k; S=~/x910-build/27/UniXNU-ipados27/scripts
M="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config/x910-ufs-root-v169-ipados27-use21.toml"
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer UNIXNU_UEFI="/Volumes/DATA/Proyectos/x910/iPad OS/sources/uefi-sheng"
rm -rf $W; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset --no-bars kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset --no-bars kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$M" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp ${USE21_ADT:-$HOME/x910-build/27/x910-payload-bl12r/kernel.macho.adt} kernel.macho.adt && cp $P/use4fk/x910-data27.dbr . && cp $P/${USE21_ADDON:-use21a}/kernel.macho.gpuaddon $P/${USE21_ADDON:-use21a}/kernel.macho.trustcache .
unset DEVELOPER_DIR
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE21-READY $(shasum -a 256 kernel.macho | cut -c1-16)" || { echo USE21-RUN-ADT-FAILED; tail -3 run_adt.log; }
