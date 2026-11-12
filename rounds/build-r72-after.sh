#!/bin/zsh
# Waits for the r71 build, then applies the r72 sources (~/x910-work/r72/apply.py) and builds r72.
R=~/x910-build/27/x910-payload/rounds
until grep -q "BUILD-r71-OK\|BUILD-r71-FAILED" $R/build-r71.out 2>/dev/null; do sleep 15; done
grep -q "BUILD-r71-OK" $R/build-r71.out || { echo "R72 skipped: r71 failed"; exit 1; }
P=~/x910-build/27/UniXNU-x910-ipados27/package
for f in QcomQrtr.c ShengQrtr.c X910FastRpc.cpp; do cp $P/$f ~/x910-work/r72/$f.before-r72; done
python3 ~/x910-work/r72/apply.py || { echo "R72 apply failed"; exit 1; }
cd $R && zsh build-kernel.sh r72 > build-r72.out 2>&1
tail -1 build-r72.out
