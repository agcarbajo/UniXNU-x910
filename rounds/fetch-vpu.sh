#!/bin/zsh
# iris1 (2026-11-11): copy the video core's signed firmware off the tablet, READ ONLY, while it sits in TWRP. Sources tried in order:
# an already mounted /vendor, Samsung's NON-HLOS partition (apnhlos, FAT: image/), the Ubuntu root (by-name linuxroot), the Android vendor logical partition. ext4 is mounted ro,noload
# (no journal replay: nothing is written), erofs is read-only by nature. Output: $OUT/vpu30_4v.mbn (name kept) + FETCH-VPU-OK.
set -u
S=${X910_ADB_SERIAL:?set X910_ADB_SERIAL}; OUT=${1:-$HOME/x910-build/27/x910-payload/iris1-fw}; mkdir -p $OUT
a() { adb -s $S shell "$@" 2>&1 }
adb -s $S shell getprop ro.twrp.version 2>/dev/null | grep -q . || { echo NOT-TWRP; exit 1; }
find_fw() { a "find $1 -maxdepth 6 \( -name 'vpu30*' -o -name 'vpu*.mbn' -o -name 'vpu*.mdt' \) 2>/dev/null | head -20" }
pull() { for f in ${=1}; do adb -s $S pull "$f" $OUT/ >/dev/null 2>&1 && echo "PULLED $f $(stat -f %z $OUT/$(basename $f))"; done }
echo "== mounted"; a "mount | grep -E ' /vendor | /system_root | /linux' | cut -c1-160"
F=$(find_fw "/vendor/firmware /vendor/firmware_mnt /system_root/vendor/firmware" | grep -v 'No such')
if [ -z "$F" ]; then
  echo "== by-name"; a "ls /dev/block/by-name | tr '\n' ' '"; a "ls /dev/block/mapper 2>/dev/null | tr '\n' ' '"
  for part in /dev/block/by-name/apnhlos /dev/block/by-name/linuxroot /dev/block/mapper/vendor /dev/block/mapper/vendor_a; do
    a "[ -e $part ]" >/dev/null; T=$(a "blkid $part" | sed -n 's/.*TYPE="\([^"]*\)".*/\1/p'); echo "== $part type '$T'"
    [ -n "$T" ] || continue
    a "mkdir -p /tmp/x910ro"
    case "$T" in ext4) O="ro,noload";; *) O="ro";; esac
    a "mount -t $T -o $O $part /tmp/x910ro" | head -2
    F=$(find_fw "/tmp/x910ro/image /tmp/x910ro/firmware /tmp/x910ro/lib/firmware /tmp/x910ro/usr/lib/firmware" | grep -v 'No such')
    if [ -n "$F" ]; then echo "$F"; pull "$F"; a "umount /tmp/x910ro"; break; fi
    a "umount /tmp/x910ro" >/dev/null
  done
else echo "$F"; pull "$F"; fi
ls -la $OUT; ls $OUT | grep -q 'vpu' && echo FETCH-VPU-OK || echo FETCH-VPU-NONE
