#!/bin/zsh
# build-kernel.sh LABEL: build the X910 iPadOS 27 kernel (UniXNU-x910-ipados27 working tree) and copy it to x910-payload/LABEL-kernel.macho.
set -u
L=$1; P=~/x910-build/27/x910-payload
export DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer
export PATH=$HOME/x910-build/bin27:$HOME/x910-build/bin:$HOME/x910-build/src/dtc:/opt/local/bin:$PATH
cd ~/x910-build/27/UniXNU-ipados27 || exit 1
# disk1: every build leaves a ~673 MB LTO reference tree keyed by its inputs; 63 of them filled the internal disk (r39: ENOSPC). Keep 4.
F=out/x910/ipados-27.0.1-24A446/x910_ipados27_minimal/tree/build/xnu/fileset-reference
ls -dt $F/lto-* 2>/dev/null | tail -n +5 | while read d; do case "$d" in */fileset-reference/lto-*) rm -rf "$d";; esac; done
./unixnu build kernel -D ~/x910-build/27/UniXNU-x910-ipados27 > $P/rounds/build-$L.log 2>&1; rc=$?
K=~/x910-build/27/UniXNU-ipados27/out/x910/ipados-27.0.1-24A446/x910_ipados27_minimal/kernel/kernel.macho
echo "exit=$rc" >> $P/rounds/build-$L.log
if [ $rc = 0 ] && [ -f $K ]; then cp $K $P/$L-kernel.macho; echo "BUILD-$L-OK $(shasum -a 256 $P/$L-kernel.macho | cut -c1-16)"; else echo "BUILD-$L-FAILED rc=$rc"; /usr/bin/grep -n 'error' $P/rounds/build-$L.log | head -20; fi
