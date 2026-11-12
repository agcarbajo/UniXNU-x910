#!/bin/zsh
# night11: after perf63a's round.sh ends (restore done), run perf64a = r90 (719 MHz GPU, edge, x3, ls-keep) + v184 + addon perf64a (audio4, helper lskeep child), twice (the second boot should keep the LaunchServices database).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "ROUND-DONE" $R/round-perf63a.log 2>/dev/null; do sleep 10; done
sleep 5
cd $R && X910_ROOT=~/x910-work/ipados LABELS="perf64a perf64b" KERNEL=$P/r90-kernel.macho MENU_perf64a=$HOME/x910-work/ipados/config/x910-ufs-root-v184-ipados27-perfedge.toml MENU_perf64b=$HOME/x910-work/ipados/config/x910-ufs-root-v184-ipados27-perfedge.toml ADDON=$P/perf64a TOP=1 NOGD=1 CRASHLOGS=4 EXTRA_CMDS="lskeep ioprop+/chosen+x910-gpu-dcvs" zsh window191.sh > window191c.out 2>&1
echo CHAIN-N11A-DONE
