#!/bin/zsh
# build-after.sh PREV NEXT: build kernel NEXT once build PREV has finished (one build at a time in the tree).
P=~/x910-build/27/x910-payload
until [ -f $P/$1-kernel.macho ] || /usr/bin/grep -q 'BUILD-.*-FAILED\|^exit=' $P/rounds/build-$1.log 2>/dev/null; do sleep 20; done
zsh $P/rounds/build-kernel.sh $2
