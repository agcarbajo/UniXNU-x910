#!/bin/zsh
# use28 (2026-11-11 afternoon, candidate) = use27 + hardware video decode: kernel r103 (Iris video core driver with its decode
# service on by default, rail/bus votes, the videodecoders union) sealed with the v180 args (unchanged: they have no room for more),
# ADT bl13, addon iris7a (use29a recipe + helper with irisdec/vtdec + fw/ with the video firmware vpu30_4v.mbn +
# videodecoders/H8.videodecoder, the VideoToolbox plug-in). Usage: make-use28.sh KERNEL
set -u
KSRC=$1; P=~/x910-build/27/x910-payload; W=$P/use28k; S=~/x910-build/27/UniXNU-ipados27/scripts
M="${X910_ROOT:-/Volumes/DATA/Proyectos/x910/iPad OS}/config/x910-ufs-root-v180-ipados27-use24.toml"
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer UNIXNU_UEFI="/Volumes/DATA/Proyectos/x910/iPad OS/sources/uefi-sheng"
rm -rf $W; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset --no-bars kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset --no-bars kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$M" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp ${USE28_ADT:-$HOME/x910-build/27/x910-payload-bl13/kernel.macho.adt} kernel.macho.adt && cp $P/use4fk/x910-data27.dbr . && cp $P/${USE28_ADDON:-iris7a}/kernel.macho.gpuaddon $P/${USE28_ADDON:-iris7a}/kernel.macho.trustcache .
unset DEVELOPER_DIR
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE28-READY $(shasum -a 256 kernel.macho | cut -c1-16)" || { echo USE28-RUN-ADT-FAILED; tail -3 run_adt.log; }
