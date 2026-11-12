# x910-ubuntu-boot-set

> Ubuntu on the X910 needs 4 partitions (boot, init_boot, vendor_boot, dtbo) from its own set; boot alone hangs at the Samsung logo

2026-11-09: Ubuntu sat forever at the Samsung logo with the right `boot` (d94fd612). Cause: on 2026-11-04 the owner switched to Android (One UI 8) with Ubuntu's boot-set tool, which writes boot + init_boot + vendor_boot + dtbo; later only `boot` went back to Ubuntu, so the Ubuntu kernel ran with Android's init_boot (43689d6b), vendor_boot (49208837, cmdline `firmware_class.path=/vendor/firmware_mnt/image`) and dtbo (a181c572). Proof: linuxroot superblock clean, mount count and last write unchanged since 11-04 (root never mounted).

Sets live on linuxroot: `.gts9u-root/slots/a2d1c2569f023e3b7412241aafbc291f/root/var/lib/gts9u-boot-sets/{ubuntu,android}/` (mount in TWRP with `mount -t ext4 -o ro,noload /dev/block/sda35 /tmp/ubu`). Ubuntu 26.04.1 set: boot d94fd612, init_boot ad86a505, vendor_boot 92332a3d, dtbo c17418be. Android: boot bb7be3ce + the three above. Mac copies: ~/x910-work/ubuntu-boot/ (ubuntu-set/, android-now/, ubuntu-boot-d94fd612.img).

**Why:** a whole Ubuntu outage (11-08 to 11-09) came from restoring one partition of a four-partition set.
**How to apply:** when the owner asks for Ubuntu, check all four hashes against the ubuntu set and write the missing ones (dd + readback), not just boot. iPadOS only needs `boot` = UEFI v27 (358e8a72); the other three do not matter to it. Related: [x910-partition-authority](x910-partition-authority.md), [x910-autonomous-loop](x910-autonomous-loop.md).
