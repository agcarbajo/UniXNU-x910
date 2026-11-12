#!/bin/zsh
# Run the host metal2vulkan CLI over a directory of GL shader dumps (<hash>-t1.bc vertex, -t2.bc fragment); one line per shader.
M=~/x910-build/27/UniXNU-ipados27/.cache/gpu-reference/metal2vulkan; CLI=$M/target/release/metal2vulkan
PR=$M/crates/metal2vulkan-validation/profiles/lunarg-desktop-baseline-2023.json; O=/tmp/claude-501/-Users-agcar-Proyectos/f3dd0e79-a637-4ca1-9a4b-87bf9d4ae47c/scratchpad/m2v; mkdir -p $O
export PATH=/opt/local/libexec/llvm-22/bin:$PATH
for f in $1/*.bc; do
  b=$(basename $f .bc); extra=(--color-format 0:RGBA8Unorm)
  out=$(perl -e 'alarm 60; exec @ARGV' $CLI $f $O/$b.spv --profile $PR --function '#main' $extra 2>&1 | grep -v "wrote repro" | tr '\n' ' ' | cut -c1-300)
  echo "$b: $out"
done
