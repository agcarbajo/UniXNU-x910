#!/bin/zsh
# night11: perf65a/perf65b = r91 (x3 counters) + v185 (edge, battery, wdt 720) + addon perf65a (helper: lskeep child fixed). perf65a
# enables bluetoothd for the next boot (audiomxd's BT plug-in loop); perf65b shows whether the loop and the LaunchServices rebuild are gone.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "BUILD-r91" $R/build-r91.out 2>/dev/null; do sleep 5; done
grep -q "BUILD-r91-OK" $R/build-r91.out || { echo "r91 build failed"; exit 1; }
M=$HOME/x910-work/ipados/config/x910-ufs-root-v185-ipados27-perfedge2.toml
cd $R && X910_ROOT=~/x910-work/ipados LABELS="perf65a" KERNEL=$P/r91-kernel.macho MENU_perf65a=$M ADDON=$P/perf65a TOP=1 NOGD=1 PRE_CMDS="enablejob+com.apple.bluetoothd" EXTRA_CMDS="lskeep ioprop+/chosen+x910-x3 ioprop+/chosen+x910-gpu-dcvs" zsh window192.sh > window192a.out 2>&1
grep -q WINDOW192-DONE window192a.out || { echo "perf65a did not finish"; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados LABELS="perf65b" KERNEL=$P/r91-kernel.macho MENU_perf65b=$M ADDON=$P/perf65a TOP=1 NOGD=1 PRE_CMDS="alive+bluetoothd" EXTRA_CMDS="lskeep alive+bluetoothd ioprop+/chosen+x910-x3 ioprop+/chosen+x910-gpu-dcvs" zsh window192.sh > window192b.out 2>&1
echo CHAIN-N11B-DONE
