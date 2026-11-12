#!/bin/zsh
# night11, replaces chain-n11e: once the tablet is back from the hung use27t boot and that round restored use26:
# 1. fetch the video firmware read-only in TWRP (fetch-vpu.sh) and build addon iris1a;
# 2. validate the use27 candidate twice (menu v187 = use args with a 12 min watchdog);
# 3. video step 0 (window195, vid0a);  4. Iris stage 1 (window196, iris1a, kernel r97).
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "ROUND-DONE" $R/round-use27t.log 2>/dev/null; do sleep 15; done
sleep 5
cd $R && zsh fetch-vpu.sh > fetch-vpu.out 2>&1
cd $R && zsh make-iris-addon.sh iris1a > make-iris1a.out 2>&1
cd $R && X910_ROOT=~/x910-work/ipados LABELS="use27v use27w" MENU=$HOME/x910-work/ipados/config/x910-ufs-root-v187-ipados27-use27test.toml zsh window194.sh > window194b.out 2>&1
grep -q WINDOW194-DONE window194b.out || { echo "use27 validation did not finish"; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados LABELS="vid0a" zsh window195.sh > window195.out 2>&1
grep -q WINDOW195-DONE window195.out || { echo "vid0a did not finish"; exit 1; }
[ -f $P/r97-kernel.macho ] && [ -d $P/iris1a ] && { cd $R && X910_ROOT=~/x910-work/ipados LABELS="iris1a" zsh window196.sh > window196.out 2>&1; }
echo CHAIN-N11F-DONE
