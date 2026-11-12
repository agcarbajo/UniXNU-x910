#!/usr/bin/env bash
set -euo pipefail
root=/mnt/x910-ipados/artifacts/xnu-linux
project=/mnt/x910-ipados
mkdir -p "$root/host/bin" "$root/hostinc/mach-o" "$root/Platforms/iPhoneOS.platform"
for file in xcrun xnu-clang; do
  cp "$project/tools/xnu-linux/$file" "$root/host/bin/$file"
  chmod +x "$root/host/bin/$file"
done
ln -sfn xnu-clang "$root/host/bin/xnu-clang++"
cp -a "$project/sources/hackios-xnu-kernel/xnu-deps/hostinc/." "$root/hostinc/"
for name in loader nlist fat; do
  cp "$root/xnu-original/EXTERNAL_HEADERS/mach-o/$name.h" "$root/hostinc/mach-o/"
done
if [[ ! -x "$root/host/bin/migcom" ]]; then
  cd "$root/tree/refer/bootstrap_cmds"
  autoreconf --install > "$root/build-mig.log" 2>&1
  ./configure --prefix="$root/host" >> "$root/build-mig.log" 2>&1
  make -j4 >> "$root/build-mig.log" 2>&1
  make install >> "$root/build-mig.log" 2>&1
fi
if [[ ! -d "$root/sdk-overlay" ]]; then
  mkdir "$root/sdk-overlay"
  cp -rs "$root/sdks/iPhoneOS16.5.sdk/"* "$root/sdk-overlay/"
fi
echo "Host compiler, cross resolver, real MIG and SDK overlay prepared. XNU has not been built."
