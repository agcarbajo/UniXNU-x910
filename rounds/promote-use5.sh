#!/bin/zsh
# promote-use5.sh KERNEL ADDONDIR [ADT]: stage the use5 state (kernel sealed with the v94 use5 args, addon/trust from ADDONDIR, the installed
# ADT) into x910-payload/use5k and validate it with run_adt. restore-use2.sh prefers use5k once use5k/APPROVED exists (written by hand
# after a use5 validation round). Never installs anything itself.
set -u
P=~/x910-build/27/x910-payload; ROOT="/Volumes/DATA/Proyectos/x910/iPad OS"; S=~/x910-build/27/UniXNU-ipados27/scripts
export PATH="$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin" UNIXNU_UEFI="$ROOT/sources/uefi-sheng"
KSRC=$1; ADDON=$2; ADTSRC=${3:-$P/use4k/kernel.macho.adt}; MENU="$ROOT/config/x910-ufs-root-v96-ipados27-use5.toml"
W=$P/use5k; mkdir -p $W && cd $W || exit 1
cp $KSRC kernel.macho && cp kernel.macho kernel.unsealed.macho
(python3 $S/patch-xnu-entry-probe.py --panic-screen --no-reset kernel.macho > patch.log 2>&1 || python3 $S/patch-xnu-entry-probe.py --no-reset kernel.macho > patch.log 2>&1)
python3 -c "
import re,sys;t=open(sys.argv[1]).read();e=[x for x in t.split('[[entry]]') if 'id = \"ipados27-test\"' in x][0];print(re.search(r'^args = \"(.*)\"$',e,re.M)[1],end='')" "$MENU" > kernel-args.txt
UNIXNU_XNU_ARCH=arm64e UNIXNU_IOS_VERSION=27.0 python3 $S/seal-source-crypto-kernel.py --kernel-args "$(cat kernel-args.txt)" kernel.macho > seal.log 2>&1 || { echo SEAL-FAILED; exit 1; }
cp $ADTSRC kernel.macho.adt; cp $P/adsp2/x910-data27.dbr .; cp $ADDON/kernel.macho.gpuaddon $ADDON/kernel.macho.trustcache .
/opt/local/bin/python3.12 ~/x910-build/loader-test/run_adt.py kernel.macho --adt kernel.macho.adt --trustcache kernel.macho.trustcache --gpuaddon kernel.macho.gpuaddon --initrd x910-data27.dbr > run_adt.log 2>&1
tail -1 run_adt.log | grep -q PASS && echo "USE5-STAGED kernel $(shasum -a 256 kernel.macho | cut -c1-16) addon $(shasum -a 256 kernel.macho.gpuaddon | cut -c1-16)" || { echo RUN-ADT-FAILED; tail -3 run_adt.log; }
