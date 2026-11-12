#!/bin/zsh
R=~/x910-build/27/x910-payload/rounds
until grep -q "BUILD-r73-OK\|BUILD-r73-FAILED" $R/build-r73.out 2>/dev/null; do sleep 15; done
cp ~/x910-build/27/UniXNU-x910-ipados27/package/ShengQrtr.c ~/x910-work/r72/ShengQrtr.c.r73
python3 ~/x910-work/r72/apply-r74.py || exit 1
cd $R && zsh build-kernel.sh r74 > build-r74.out 2>&1; tail -1 build-r74.out
