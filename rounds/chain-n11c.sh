#!/bin/zsh
# night11: perf66a = r92 (adaptive frame floors, x910-ls status) + v185 + addon perf66a (plugin gl61: damage-limited twin copy back). Captures
# audiomxd's and launchd's live log lines (still looping with bluetoothd enabled) and the LaunchServices keep status.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "BUILD-r92" $R/build-r92.out 2>/dev/null; do sleep 5; done
grep -q "BUILD-r92-OK" $R/build-r92.out || { echo "r92 build failed"; exit 1; }
M=$HOME/x910-work/ipados/config/x910-ufs-root-v185-ipados27-perfedge2.toml
cd $R && X910_ROOT=~/x910-work/ipados LABELS="perf66a" KERNEL=$P/r92-kernel.macho MENU_perf66a=$M ADDON=$P/perf66a TOP=1 NOGD=1 PRE_CMDS="ioprop+/chosen+x910-ls oslog+3+audiomxd+0x180+30 oslog+3+launchd+0x180+30" EXTRA_CMDS="lskeep alive+bluetoothd ioprop+/chosen+x910-x3 ioprop+/chosen+x910-gpu-dcvs oslog+2+audiomxd+0x180+30 oslog+2+launchd+0x180+30 oslog+2+bluetoothd+0x180+30" zsh window192.sh > window192c.out 2>&1
echo CHAIN-N11C-DONE
