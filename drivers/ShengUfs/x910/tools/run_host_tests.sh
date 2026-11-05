#!/bin/sh
# Host tests of the X910 ShengUfs fork with ASan/UBSan. Usage: run_host_tests.sh <output-dir> [openssl-prefix]
set -eu
src=$(cd "$(dirname "$0")/../.." && pwd)
out=$1
ssl=${2:-/opt/local}
mkdir -p "$out"
python3 "$src/x910/tools/check_x910_source.py" "$src"
flags="-std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined -fno-sanitize-recover=all -g"
for t in X910Layout X910Write RootLayout SmmuTakeover RootCommands RootWindowRead RootDiagnostics RootPublication TransferPoll; do
  extra=""
  [ "$t" = RootLayout ] && extra="-I$ssl/include -L$ssl/lib -lcrypto"
  clang++ $flags "$src/tests/$t.cpp" $extra -o "$out/$t"
  "$out/$t" > "$out/$t.log" 2>&1 || { echo "FAIL: $t"; cat "$out/$t.log"; exit 1; }
  echo "PASS: $t: $(tail -1 "$out/$t.log")"
done
