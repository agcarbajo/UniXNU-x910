#!/bin/zsh
# night11: once the tablet is back from the hung use27t boot (owner's forced reboot or the watchdog at ~11:20) and that round's own
# restore of use26 is done: validate the use27 candidate (r96 + addon use29a) twice with the use args but a 12 min watchdog (menu
# v187), then the video step-0 measurement (window195, vid0a). Nothing is approved here: the photos are read first.
R=~/x910-build/27/x910-payload/rounds; P=~/x910-build/27/x910-payload
until grep -q "ROUND-DONE" $R/round-use27t.log 2>/dev/null; do sleep 15; done
sleep 5
cd $R && X910_ROOT=~/x910-work/ipados LABELS="use27v use27w" MENU=$HOME/x910-work/ipados/config/x910-ufs-root-v187-ipados27-use27test.toml zsh window194.sh > window194b.out 2>&1
grep -q WINDOW194-DONE window194b.out || { echo "use27 validation did not finish"; exit 1; }
cd $R && X910_ROOT=~/x910-work/ipados LABELS="vid0a" zsh window195.sh > window195.out 2>&1
echo CHAIN-N11E-DONE
