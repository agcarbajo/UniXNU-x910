#!/system/bin/sh
# Capture script for a FUTURE TWRP session; no device or host disks are written.
set -eu
test -n "$(getprop ro.twrp.version)"
grep -q 'androidboot.em.model=SM-X910' /proc/cmdline
out="/tmp/x910-ufs-$(date +%Y%m%d-%H%M%S)"
test ! -e "$out"
mkdir "$out"
cat /proc/cmdline > "$out/cmdline.txt"
ls -l /dev/block/by-name > "$out/by-name.txt"
cat /proc/partitions > "$out/partitions.txt"
for sys in /sys/class/block/sd?; do
    test -e "$sys" || continue
    test ! -e "$sys/partition" || continue
    name="${sys##*/}"
    dev="/dev/block/$name"
    test -b "$dev"
    block="$(cat "$sys/queue/logical_block_size")"
    bytes="$(blockdev --getsize64 "$dev")"
    test "$block" -eq 4096
    test "$bytes" -ge 8388608
    test "$((bytes % block))" -eq 0
    tail_lba="$((bytes / block - 1024))"
    {
        echo "node=$dev"
        echo "sysfs=$(readlink -f "$sys")"
        echo "total_bytes=$bytes"
        echo "block_bytes=$block"
        echo "tail_first_lba=$tail_lba"
        cat "$sys/device/vendor" "$sys/device/model"
    } > "$out/$name.identity.txt"
    dd if="$dev" of="$out/$name.head.bin" bs=4096 count=1024
    dd if="$dev" of="$out/$name.tail.bin" bs=4096 skip="$tail_lba" count=1024
done
test -b /dev/block/by-name/boot
dd if=/dev/block/by-name/boot of="$out/boot.img" bs=4194304
sha256sum "$out"/*.bin "$out/boot.img" > "$out/SHA256SUMS"
echo "Read-only capture ready: $out"
echo 'Pull this directory to the PC before leaving TWRP; /tmp is RAM.'
