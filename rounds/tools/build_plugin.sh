#!/bin/zsh
# build_plugin.sh TAG: Turnip + plugin build (logs in rounds/build-tu-TAG.log, build-TAG.log), dSYM saved to ~/x910-work/syms/TAG.
TAG=$1; cd ~/x910-build/27/UniXNU-ipados27
export DEVELOPER_DIR=/Applications/Xcode_26.6.app/Contents/Developer PATH="$HOME/x910-build/glslang/bin:$HOME/x910-build/shaderc/bin:$HOME/.cargo/bin:$HOME/x910-build/bin27nm:$HOME/x910-build/bin27:$HOME/x910-build/bin:/opt/local/bin:/usr/bin:/bin:/usr/sbin:/sbin"
L=~/x910-build/27/x910-payload/rounds
python3 scripts/build-turnip-darwin.py --target ios27 > $L/build-tu-$TAG.log 2>&1; echo "turnip exit $?"; grep -n ' error' $L/build-tu-$TAG.log | head -5
python3 scripts/build-adreno-metal-plugin.py --target ios27 --no-replay > $L/build-$TAG.log 2>&1; rc=$?; echo "plugin exit $rc"; tail -2 $L/build-$TAG.log | cut -c1-160
[ $rc = 0 ] && mkdir -p ~/x910-work/syms/$TAG && rm -rf ~/x910-work/syms/$TAG/NativeAdrenoMetal.dSYM && cp -a build/adreno-metal-plugin27/NativeAdrenoMetal.dSYM ~/x910-work/syms/$TAG/
echo "BUILD-$TAG-DONE"
