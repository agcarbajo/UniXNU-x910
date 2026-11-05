// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
// SM-X910 (Galaxy Tab S9 Ultra) placement of iPadOS 27 inside the GPT partition "ipadosroot" (UFS LUN 0, 4096-byte LBAs).
//
// The same disk holds the owner's Android (GPT "userdata", sda34) and the iOS 17 port inside "ipadosroot":
//   [0, 8948 MiB)            SHNGROOT v1 manifest + OS17 + SystemOS17          (tools/write_ipados_root.py)
//   [111.22 GiB, 127.22 GiB) SHNGDATA 17 store (first LBA 245448319), then its log/export to the end
// Upstream ShengUfs selects "userdata" and puts Data and the log at the END of the partition; on this tablet that would
// be Android, or the iOS 17 Data store. This fork selects "ipadosroot" only (exact name, exact bounds, exact type) and
// uses fixed windows for iOS 27 that are checked at compile time and again before every open and every WRITE(10).
//
// Freestanding: no includes. The includer provides uint8_t/uint32_t/uint64_t (IOKit headers in the kernel, <cstdint> on the host).
namespace x910 {

constexpr uint64_t kBlock = 4096;
constexpr uint64_t kMiB = 1ULL << 20;
constexpr uint64_t kGiB = 1ULL << 30;

// GPT entry 37 (sda37), created 2026-10-25 by tools/deploy_x910_ipados_partition.py.
constexpr char kPartitionName[] = "ipadosroot";
constexpr uint64_t kPartitionFirstLba = 216293376;
constexpr uint64_t kPartitionLastLba = 249716479;
constexpr uint64_t kPartitionBlocks = kPartitionLastLba - kPartitionFirstLba + 1;
constexpr uint64_t kPartitionBytes = kPartitionBlocks * kBlock;
// Partition type 5849504f-5344-4f52-8f4f-543930313058 in GPT's on-disk (mixed-endian) byte order.
constexpr uint8_t kPartitionType[16] = { 0x4f, 0x50, 0x49, 0x58, 0x44, 0x53, 0x52, 0x4f,
                                         0x8f, 0x4f, 0x54, 0x39, 0x30, 0x31, 0x30, 0x58 };

// ---- Protected iOS 17 regions (partition-relative bytes) -----------------------------------------------------------
constexpr uint64_t kIos17RootEnd = 8948 * kMiB;         // [0, 8948 MiB): manifest at 0, OS at 1 MiB, SystemOS at 0x16a600000
constexpr uint64_t kIos17DataStart = 111 * kGiB;        // [111 GiB, end): SHNGDATA 17 at 111.22 GiB, its log and export
constexpr uint64_t kIos17DataFirstLba = 245448319;      // the 17 store header, read (never written) as a diagnostic

// ---- iOS 27 windows (partition-relative bytes) ---------------------------------------------------------------------
// Root slot: SHNGROOT v2 manifest at its first block; every window and object of that manifest lies inside the slot, after
// the manifest block. Manifest offsets and image_bytes count from the partition start (artifacts/ipados-root27/root27-layout.json).
constexpr uint64_t kRoot27Base = 16 * kGiB;
constexpr uint64_t kRoot27Bytes = 16 * kGiB;
// Data store (NativeRamBlock overlay: 1 header + bitmap + pages): starts at the region's first block whatever its size,
// so the store never moves with the seed size or a boot argument. 16 GiB of pages + header + bitmap fit (4194433 blocks).
constexpr uint64_t kData27Base = 32 * kGiB;
constexpr uint64_t kData27Bytes = 16 * kGiB + 64 * kMiB;
// Log region: export (256 MiB) then the log (32 MiB), one write window, as upstream's layout below the end; fixed here.
constexpr uint64_t kLog27Base = 64 * kGiB;
constexpr uint64_t kExport27Bytes = 256 * kMiB;
constexpr uint64_t kLog27Bytes = 32 * kMiB;
constexpr uint64_t kLog27RegionBytes = 1 * kGiB;         // reserved; only the first kExport27Bytes + kLog27Bytes are used

enum class Region : uint32_t { Data27 = 1, Log27 = 2 };

constexpr bool overlaps (uint64_t a, uint64_t aBytes, uint64_t b, uint64_t bBytes)
{
  return aBytes && bBytes && a < b + bBytes && b < a + aBytes;
}

// A partition-relative byte range a 27 window may cover: inside the partition, 4 KiB aligned, clear of both iOS 17
// regions. Null when allowed, else a static reason.
constexpr const char *checkRange (uint64_t offset, uint64_t bytes)
{
  if (!bytes) return "X910 empty range";
  if ((offset | bytes) & (kBlock - 1)) return "X910 range not 4 KiB aligned";
  if (offset >= kPartitionBytes || bytes > kPartitionBytes - offset) return "X910 range leaves ipadosroot";
  if (overlaps (offset, bytes, 0, kIos17RootEnd)) return "X910 range overlaps the iOS 17 root";
  if (overlaps (offset, bytes, kIos17DataStart, kPartitionBytes - kIos17DataStart)) return "X910 range overlaps the iOS 17 Data/log";
  return nullptr;
}

constexpr uint64_t regionBase (Region region) { return region == Region::Data27 ? kData27Base : kLog27Base; }
constexpr uint64_t regionBytes (Region region)
{
  return region == Region::Data27 ? kData27Bytes : kExport27Bytes + kLog27Bytes;
}

// A write window [firstLba, firstLba + blocks) in absolute LUN 0 LBAs: allowed only inside the fixed region of its kind,
// which itself passes checkRange and lies clear of the 27 root slot and of the other region. Null when allowed.
constexpr const char *checkWriteLbas (uint64_t firstLba, uint64_t blocks, Region region)
{
  if (region != Region::Data27 && region != Region::Log27) return "X910 unknown write region";
  if (!blocks) return "X910 empty write window";
  if (firstLba < kPartitionFirstLba || firstLba > kPartitionLastLba || blocks > kPartitionLastLba - firstLba + 1)
    return "X910 write window leaves ipadosroot";
  const uint64_t offset = (firstLba - kPartitionFirstLba) * kBlock, bytes = blocks * kBlock;
  if (const char *bad = checkRange (offset, bytes)) return bad;
  if (overlaps (offset, bytes, kRoot27Base, kRoot27Bytes)) return "X910 write window overlaps the iOS 27 root";
  if (offset < regionBase (region) || bytes > regionBytes (region) || offset - regionBase (region) > regionBytes (region) - bytes)
    return "X910 write window outside its fixed region";
  return nullptr;
}

// Exact identity of the partition the GPT names "ipadosroot". Null when it is the expected one.
inline const char *checkPartition (uint64_t firstLba, uint64_t lastLba, const uint8_t type[16])
{
  if (firstLba != kPartitionFirstLba || lastLba != kPartitionLastLba) return "X910 ipadosroot bounds differ from the compiled ones";
  for (unsigned i = 0; i < 16; ++i)
    if (type[i] != kPartitionType[i]) return "X910 ipadosroot type GUID differs";
  return nullptr;
}

constexpr uint64_t root27FirstLba () { return kPartitionFirstLba + kRoot27Base / kBlock; }
constexpr uint64_t root27LastLba () { return root27FirstLba () + kRoot27Bytes / kBlock - 1; }
constexpr uint64_t data27FirstLba () { return kPartitionFirstLba + kData27Base / kBlock; }
constexpr uint64_t data27MaxBlocks () { return kData27Bytes / kBlock; }
constexpr uint64_t export27FirstLba () { return kPartitionFirstLba + kLog27Base / kBlock; }
constexpr uint64_t log27FirstLba () { return export27FirstLba () + kExport27Bytes / kBlock; }

// The Data store window NativeUfs opens for `blocks` (NativeRamBlock windowBlocks: header + bitmap + pages). Its first block
// is fixed; the size only decides whether it fits. Null with *first set, else a reason and *first untouched.
inline const char *planData27 (uint64_t partitionFirst, uint64_t partitionLast, uint64_t blocks, uint64_t *first)
{
  if (partitionFirst != kPartitionFirstLba || partitionLast != kPartitionLastLba) return "X910 partition is not the compiled ipadosroot";
  if (!blocks) return "size";
  const uint64_t at = partitionFirst + kData27Base / kBlock;
  if (const char *bad = checkWriteLbas (at, blocks, Region::Data27)) return bad;
  *first = at;
  return nullptr;
}

// The log write window: export region then the log, [exportFirst, exportFirst + exportBlocks + logBlocks).
inline const char *planLog27 (uint64_t partitionFirst, uint64_t partitionLast, uint64_t exportBlocks, uint64_t logBlocks,
                              uint64_t *exportFirst, uint64_t *logFirst)
{
  if (partitionFirst != kPartitionFirstLba || partitionLast != kPartitionLastLba) return "X910 partition is not the compiled ipadosroot";
  if (exportBlocks * kBlock != kExport27Bytes || logBlocks * kBlock != kLog27Bytes) return "X910 log geometry";
  const uint64_t at = partitionFirst + kLog27Base / kBlock;
  if (const char *bad = checkWriteLbas (at, exportBlocks + logBlocks, Region::Log27)) return bad;
  *exportFirst = at;
  *logFirst = at + exportBlocks;
  return nullptr;
}

// ---- Compile-time proof of the layout ------------------------------------------------------------------------------
static_assert (kPartitionBytes == 136901033984ULL, "ipadosroot size (tools/write_ipados_root.py)");
static_assert (sizeof (kPartitionName) == 11, "exact name, NUL included");
static_assert (kIos17DataFirstLba > kPartitionFirstLba &&
               (kIos17DataFirstLba - kPartitionFirstLba) * kBlock >= kIos17DataStart, "17 Data store inside its protected region");
static_assert (kIos17RootEnd <= kRoot27Base, "27 root slot above the 17 root");
static_assert (!checkRange (kRoot27Base, kRoot27Bytes), "27 root slot allowed");
static_assert (!checkRange (kData27Base, kData27Bytes), "27 Data region allowed");
static_assert (!checkRange (kLog27Base, kLog27RegionBytes), "27 log region allowed");
static_assert (!overlaps (kRoot27Base, kRoot27Bytes, kData27Base, kData27Bytes), "root and Data apart");
static_assert (!overlaps (kRoot27Base, kRoot27Bytes, kLog27Base, kLog27RegionBytes), "root and log apart");
static_assert (!overlaps (kData27Base, kData27Bytes, kLog27Base, kLog27RegionBytes), "Data and log apart");
static_assert (kExport27Bytes + kLog27Bytes <= kLog27RegionBytes, "log and export inside the log region");
static_assert (!checkWriteLbas (data27FirstLba (), data27MaxBlocks (), Region::Data27), "the whole Data region is writable");
static_assert (!checkWriteLbas (export27FirstLba (), (kExport27Bytes + kLog27Bytes) / kBlock, Region::Log27), "export + log writable");
static_assert (checkWriteLbas (root27FirstLba (), 1, Region::Data27), "the 27 root is never writable");
static_assert (checkWriteLbas (kPartitionFirstLba, 1, Region::Data27), "the 17 root is never writable");
static_assert (checkWriteLbas (kIos17DataFirstLba, 1, Region::Data27), "the 17 Data store is never writable");
static_assert (checkWriteLbas (data27FirstLba (), 1, Region::Log27), "regions are not interchangeable");
static_assert (1 + 128 + 4194304 <= data27MaxBlocks (), "a 16 GiB Data seed (windowBlocks) fits");
static_assert (root27LastLba () <= 0xffffffffULL && log27FirstLba () + kLog27Bytes / kBlock <= 0xffffffffULL &&
               kPartitionLastLba <= 0xffffffffULL, "READ(10)/WRITE(10) reach every window");

}  // namespace x910
