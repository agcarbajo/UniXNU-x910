#!/bin/zsh
# use4f: the use4 state (v84 args, addon app4, use4's ADT) on a kernel with the addon-truncate fix (r36+): sealed into use4fk, checked
# with run_adt. restore-use2.sh prefers it once use4fk/APPROVED exists (written after a verified boot). Usage: make-use4f.sh KERNEL
set -u
KSRC=$1; P=~/x910-build/27/x910-payload; W=$P/use4fk; S=~/x910-build/27/UniXNU-ipados27/scripts
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
rm -rf $W; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset kernel.macho > patch.log 2>&1)
cp $P/use4k/kernel-args.txt kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp $P/use4k/kernel.macho.adt $P/use4k/x910-data27.dbr . && cp $P/app4/kernel.macho.gpuaddon $P/app4/kernel.macho.trustcache .
unset DEVELOPER_DIR
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE4F-READY $(shasum -a 256 kernel.macho | cut -c1-16)" || { echo USE4F-RUN-ADT-FAILED; tail -3 run_adt.log; }
