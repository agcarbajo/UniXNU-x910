#!/bin/zsh
# night11: perf66a hung at the Apple logo (r92 + gl61 addon + first boot with a kept LaunchServices store). perf67a = r92 + addon perf65a
# (gl60 plugin, same helper): hangs -> r92 or the kept store; boots -> the gl61 plugin.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "CHAIN-N11C-DONE" $R/chain-n11c.out 2>/dev/null; do sleep 5; done
M=$HOME/x910-work/ipados/config/x910-ufs-root-v185-ipados27-perfedge2.toml
cd $R && X910_ROOT=~/x910-work/ipados LABELS="perf67a" KERNEL=$P/r92-kernel.macho MENU_perf67a=$M ADDON=$P/perf65a TOP=1 NOGD=1 PRE_CMDS="ioprop+/chosen+x910-ls oslog+3+audiomxd+0x180+30 oslog+3+launchd+0x180+30" EXTRA_CMDS="lskeep alive+bluetoothd ioprop+/chosen+x910-gpu-dcvs ioprop+/chosen+x910-cpufreq" zsh window192.sh > window192d.out 2>&1
echo CHAIN-N11D-DONE
