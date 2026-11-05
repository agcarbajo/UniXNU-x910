// SPDX-License-Identifier: BSD-2-Clause-Patent
#pragma once
// Shared production parser. Requires hostRead4k, SHA256, diagnostics and C memory primitives.
// X910 fork: the root is the GPT partition "ipadosroot" (exact name, bounds and type; X910Layout.h), never "userdata";
// the iOS 27 manifest is read at the fixed slot kRoot27Base inside it, and the iOS 17 manifest at its start is checked
// to end inside its protected region. Manifest offsets and image_bytes are measured from the START OF THE PARTITION
// (contract of artifacts/ipados-root27/root27-layout.json); every window and object must lie in the 27 slot after the
// manifest block, [kRoot27Base + 4096, kRoot27Base + kRoot27Bytes). "userdata*" fields keep upstream's names and describe
// the view [partition start, end of the 27 slot) that those offsets index.
#include "X910Layout.h"
// ---- LUN 0 GPT and the root-image manifest -------------------------------------------------
struct RootWindow {
  char name[32];
  uint64_t offset;   // bytes from the start of the userdata partition
  uint64_t size;     // bytes
  uint8_t sha256[32];
};

struct RootLayout {
  uint64_t userdataFirst, userdataLast;   // 4096-byte LBAs on LUN 0; X910: [ipadosroot start, end of the 27 slot at 32 GiB)
  uint64_t manifestLba;                   // X910: the 27 manifest, ipadosroot + 16 GiB
  uint64_t partitionFirst, partitionLast; // X910: the whole ipadosroot partition (checked equal to the compiled bounds)
  uint64_t ios17ImageBytes;               // X910: image size of the iOS 17 manifest at the partition start (0 when absent)
  uint32_t ios17Manifest;                 // X910: 0 absent, 1 present and inside [0, 8948 MiB)
  uint32_t ios17DataMagic0, ios17DataMagic1; // X910: first 8 bytes at the iOS 17 store header LBA (diagnostic, read only)
  uint64_t imageBytes;                    // size of the flashed root image from the manifest (0 when none)
  uint64_t gptEntriesLba;                 // GPT facts recorded for the persistent store's before/after comparison
  uint32_t gptHeaderCrc, gptEntriesCrc, gptEntryCount;
  uint32_t windows;
  RootWindow window[4];
  uint32_t objects;                       // version 2: data the kernel reads itself (policy tables, firmware)
  RootWindow object[4];
  uint32_t manifestStatus;                // 0 ok, 1 no manifest magic, 2 bad version/count, 3 hash, 4 bounds, 5 names, 6 overlap, 7 attributes
  uint32_t magic0, magic1;                // first 8 bytes of the partition's first block
  uint32_t ext4Magic;                     // 16 bits at byte 1080 of the partition (0xef53 on Linux ext4)
  uint32_t ext4Blocks;                    // s_blocks_count_lo at byte 1028
};

static uint8_t gScratch[kDataMax];

static uint32_t le32 (const uint8_t *at)
{
  return uint32_t (at[0]) | (uint32_t (at[1]) << 8) | (uint32_t (at[2]) << 16) | (uint32_t (at[3]) << 24);
}

static uint64_t le64 (const uint8_t *at)
{
  return uint64_t (le32 (at)) | (uint64_t (le32 (at + 4)) << 32);
}

// GPT uses the reflected IEEE CRC32 polynomial. The header CRC field is zero
// during its own checksum; array CRC covers exactly count * entrySize bytes.
static uint32_t rootCrc32 (const uint8_t *data, size_t bytes, bool header = false)
{
  uint32_t crc = 0xffffffffU;
  for (size_t i = 0; i < bytes; ++i) {
    crc ^= header && i >= 16 && i < 20 ? 0 : data[i];
    for (unsigned bit = 0; bit < 8; ++bit)
      crc = (crc >> 1) ^ (0xedb88320U & (0U - (crc & 1)));
  }
  return ~crc;
}

static bool rootEntryUsed (const uint8_t *entry)
{
  uint8_t used = 0;
  for (unsigned i = 0; i < 16; ++i) used |= entry[i];
  return used != 0;
}

// X910 iOS 17 manifest at the partition start: absent, or SHNGROOT version 1/2 whose image and every entry end inside
// [0, kIos17RootEnd). Anything else is refused, so a 27 window can never be placed over a larger 17 image. Read-only.
static const char *x910CheckIos17Manifest (RootLayout *layout)
{
  if (hostRead4k (0, layout->partitionFirst, 1, gScratch) != kIOReturnSuccess) return "ipadosroot first block read";
  layout->ios17Manifest = 0;
  layout->ios17ImageBytes = 0;
  if (le32 (gScratch) != 0x474e4853U || le32 (gScratch + 4) != 0x544f4f52U) return nullptr;   // no "SHNGROOT": nothing more to keep clear
  const uint32_t version = le32 (gScratch + 8), n = le32 (gScratch + 12);
  const uint64_t imageBytes = le64 (gScratch + 16);
  if ((version != 1 && version != 2) || !n || n > 8) return "X910 iOS 17 manifest version/count";
  SHA256_CTX context;
  uint8_t digest[32];
  SHA256_Init (&context);
  SHA256_Update (&context, gScratch, 4064);
  SHA256_Final (digest, &context);
  if (memcmp (digest, gScratch + 4064, 32)) return "X910 iOS 17 manifest hash";
  if (imageBytes < 4096 || imageBytes > x910::kIos17RootEnd) return "X910 iOS 17 image exceeds its protected region";
  for (uint32_t index = 0; index < n; ++index) {
    const uint8_t *entry = gScratch + 24 + 128 * index;
    const uint64_t offset = le64 (entry + 32), size = le64 (entry + 40);
    if (offset >= x910::kIos17RootEnd || size > x910::kIos17RootEnd - offset) return "X910 iOS 17 window exceeds its protected region";
  }
  layout->ios17Manifest = 1;
  layout->ios17ImageBytes = imageBytes;
  return nullptr;
}

// Find the partition named "ipadosroot" in LUN 0's primary GPT (4096-byte sectors), check it is exactly the compiled
// one, check the iOS 17 manifest at its start, then read the iOS 27 manifest at the first block of the 27 root slot.
// Read-only. Returns false if the GPT is unusable or the partition is not exactly the expected one.
static bool findRootLayout (RootLayout *layout, const char **why)
{
  gRootDiagnostic.stage = "GPT header";
  bzero (layout, sizeof (*layout));
  if (hostRead4k (0, 1, 1, gScratch) != kIOReturnSuccess) {
    *why = "GPT header read";
    return false;
  }
  if (le32 (gScratch) != 0x20494645U || le32 (gScratch + 4) != 0x54524150U || le32 (gScratch + 84) != 128) {
    *why = "GPT header";
    return false;
  }
  uint32_t headerBytes = le32 (gScratch + 12);
  if (le32 (gScratch + 8) != 0x00010000 || headerBytes < 92 || headerBytes > 4096 ||
      le32 (gScratch + 20) || le64 (gScratch + 24) != 1 ||
      rootCrc32 (gScratch, headerBytes, true) != le32 (gScratch + 16)) {
    *why = "GPT header CRC/revision";
    return false;
  }
  uint64_t backup = le64 (gScratch + 32), first = le64 (gScratch + 40), last = le64 (gScratch + 48);
  uint32_t entriesCrc = le32 (gScratch + 88);
  uint64_t entriesLba = le64 (gScratch + 72);
  uint32_t count = le32 (gScratch + 80);
  layout->gptHeaderCrc = le32 (gScratch + 16);
  layout->gptEntriesCrc = entriesCrc;
  layout->gptEntriesLba = entriesLba;
  layout->gptEntryCount = count;
  if (entriesLba < 2 || entriesLba > 64 || !count || count > 128) {
    *why = "GPT geometry";
    return false;
  }
  uint32_t blocks = (count * 128 + 4095) / 4096;
  // This path uses READ(10), so reject geometry beyond its actual LBA range.
  if (first < entriesLba + blocks || last < first || backup <= last || backup > UINT32_MAX ||
      backup - last <= blocks) {
    *why = "GPT usable range";
    return false;
  }
  gRootDiagnostic.stage = "GPT entries";
  if (hostRead4k (0, entriesLba, blocks, gScratch) != kIOReturnSuccess) {
    *why = "GPT entries read";
    return false;
  }
  if (rootCrc32 (gScratch, count * 128) != entriesCrc) {
    *why = "GPT entries CRC";
    return false;
  }
  static_assert (sizeof (x910::kPartitionName) == 11, "ipadosroot");
  const char *const wanted = x910::kPartitionName;   // exact match, NUL included: never "userdata", never a prefix
  bool found = false;
  uint8_t partitionType[16] = {};
  for (uint32_t index = 0; index < count; index++) {
    const uint8_t *entry = gScratch + index * 128;
    if (!rootEntryUsed (entry)) continue;
    uint64_t entryFirst = le64 (entry + 32), entryLast = le64 (entry + 40);
    if (entryFirst < first || entryLast < entryFirst || entryLast > last) {
      *why = "GPT partition bounds";
      return false;
    }
    for (uint32_t prior = 0; prior < index; ++prior) {
      const uint8_t *other = gScratch + prior * 128;
      if (rootEntryUsed (other) && entryFirst <= le64 (other + 40) && le64 (other + 32) <= entryLast) {
        *why = "GPT partition overlap";
        return false;
      }
    }
    bool match = true;
    for (unsigned c = 0; c < sizeof (x910::kPartitionName); c++) {
      if (entry[56 + 2 * c] != static_cast<uint8_t> (wanted[c]) || entry[57 + 2 * c] != 0) {
        match = false;
        break;
      }
    }
    if (match) {
      if (found) {
        *why = "duplicate ipadosroot partition";
        return false;
      }
      layout->partitionFirst = le64 (entry + 32);
      layout->partitionLast = le64 (entry + 40);
      memcpy (partitionType, entry, 16);
      found = true;
    }
  }
  if (!found || layout->partitionLast < layout->partitionFirst) {
    *why = "no ipadosroot partition";
    return false;
  }
  if (const char *bad = x910::checkPartition (layout->partitionFirst, layout->partitionLast, partitionType)) {
    *why = bad;
    return false;
  }
  gRootDiagnostic.stage = "X910 iOS 17 regions";
  if (const char *bad = x910CheckIos17Manifest (layout)) {
    *why = bad;
    return false;
  }
  if (hostRead4k (0, x910::kIos17DataFirstLba, 1, gScratch) == kIOReturnSuccess) {
    layout->ios17DataMagic0 = le32 (gScratch);
    layout->ios17DataMagic1 = le32 (gScratch + 4);
  }
  // The iOS 27 root slot: the manifest at its first block, every window and object inside it, offsets from the partition start.
  layout->userdataFirst = layout->partitionFirst;
  layout->userdataLast = layout->partitionFirst + (x910::kRoot27Base + x910::kRoot27Bytes) / 4096 - 1;
  layout->manifestLba = layout->partitionFirst + x910::kRoot27Base / 4096;
  static_assert (x910::kRoot27Base >= x910::kIos17RootEnd, "27 slot above the 17 image");
  if (layout->ios17ImageBytes > x910::kRoot27Base || layout->userdataLast > layout->partitionLast) {
    *why = "X910 27 root slot";
    return false;
  }
  gRootDiagnostic.first = layout->manifestLba;
  gRootDiagnostic.last = layout->userdataLast;
  gRootDiagnostic.stage = "root manifest";
  // First block of the partition: manifest if the root image was flashed, ext4 otherwise.
  if (hostRead4k (0, layout->manifestLba, 1, gScratch) != kIOReturnSuccess) {
    *why = "X910 27 root slot first block read";
    return false;
  }
  layout->magic0 = le32 (gScratch);
  layout->magic1 = le32 (gScratch + 4);
  layout->ext4Magic = uint32_t (gScratch[1080]) | (uint32_t (gScratch[1081]) << 8);
  layout->ext4Blocks = le32 (gScratch + 1028);
  layout->manifestStatus = 1;
  if (layout->magic0 == 0x474e4853U && layout->magic1 == 0x544f4f52U) {        // "SHNGROOT"
    uint32_t version = le32 (gScratch + 8), n = le32 (gScratch + 12);
    uint64_t imageBytes = le64 (gScratch + 16);
    layout->manifestStatus = 2;
    // Version 1 holds windows only. Version 2 adds data objects (flags 3, 4096-byte blocks), which are read
    // by the kernel and never published as block devices; a version 1 parser refuses such a manifest.
    if ((version == 1 && n && n <= 4) || (version == 2 && n && n <= 8)) {
      SHA256_CTX context;
      uint8_t digest[32];
      SHA256_Init (&context);
      SHA256_Update (&context, gScratch, 4064);
      SHA256_Final (digest, &context);
      layout->manifestStatus = 3;
      if (memcmp (digest, gScratch + 4064, 32) == 0) {
        uint64_t partitionBytes = (layout->userdataLast - layout->userdataFirst + 1) * 4096ULL;
        layout->manifestStatus = 4;
        bool bounds = imageBytes >= 4096 && !(imageBytes & 4095) && imageBytes <= partitionBytes;
        for (uint32_t index = 0; index < n && bounds; index++) {
          const uint8_t *entry = gScratch + 24 + 128 * index;
          uint64_t offset = le64 (entry + 32), size = le64 (entry + 40);
          const bool isWindow = le32 (entry + 48) == 512 && le32 (entry + 52) == 1;
          const bool isObject = version == 2 && le32 (entry + 48) == 4096 && le32 (entry + 52) == 3;
          if ((offset & 4095) || offset < 4096 || (isWindow && (size & 511)) || !size || offset >= imageBytes ||
              size > imageBytes - offset || ((size + 4095) & ~4095ULL) > imageBytes - offset) {
            bounds = false;
            break;
          }
          if ((!isWindow && !isObject) || (isWindow && layout->windows == 4) || (isObject && layout->objects == 4)) {
            layout->manifestStatus = 7; bounds = false; break;
          }
          unsigned length = 0;
          while (length < 32 && entry[length] >= 0x20 && entry[length] <= 0x7e) ++length;
          if (!length || length == 32 || entry[length] != 0) {
            layout->manifestStatus = 5; bounds = false; break;
          }
          for (uint32_t prior = 0; prior < layout->windows + layout->objects; ++prior) {
            const RootWindow &other = prior < layout->windows ? layout->window[prior] : layout->object[prior - layout->windows];
            if (!strcmp (reinterpret_cast<const char *> (entry), other.name)) {
              layout->manifestStatus = 5; bounds = false; break;
            }
            // Include the final sector padding that a physical 4K read fetches.
            if (offset < other.offset + ((other.size + 4095) & ~4095ULL) &&
                other.offset < offset + ((size + 4095) & ~4095ULL)) {
              layout->manifestStatus = 6; bounds = false; break;
            }
          }
          if (!bounds) break;
          RootWindow &slot = isWindow ? layout->window[layout->windows++] : layout->object[layout->objects++];
          memcpy (slot.name, entry, 32);
          slot.name[31] = 0;
          slot.offset = offset;
          slot.size = size;
          memcpy (slot.sha256, entry + 56, 32);
        }
        if (bounds && !layout->windows) {
          layout->manifestStatus = 7;
          bounds = false;
        }
        // X910: the image ends inside the 27 slot, and every window and object (with its final sector padding) lies in the
        // slot after the manifest block and clear of both iOS 17 regions, independent of the bounds above.
        if (bounds && (imageBytes <= x910::kRoot27Base + 4096 || imageBytes > x910::kRoot27Base + x910::kRoot27Bytes)) {
          layout->manifestStatus = 4;
          bounds = false;
        }
        for (uint32_t index = 0; bounds && index < layout->windows + layout->objects; ++index) {
          const RootWindow &slot = index < layout->windows ? layout->window[index] : layout->object[index - layout->windows];
          const uint64_t padded = (slot.size + 4095) & ~4095ULL;
          if (x910::checkRange (slot.offset, padded) || slot.offset < x910::kRoot27Base + 4096 ||
              slot.offset + padded > x910::kRoot27Base + x910::kRoot27Bytes) {
            layout->manifestStatus = 4;
            bounds = false;
          }
        }
        if (bounds) {
          layout->imageBytes = imageBytes;
          layout->manifestStatus = 0;
        } else {
          layout->windows = layout->objects = 0;
        }
      }
    }
  }
  gRootDiagnostic.magic0 = layout->magic0;
  gRootDiagnostic.magic1 = layout->magic1;
  gRootDiagnostic.manifest = layout->manifestStatus;
  gRootDiagnostic.windows = layout->windows;
  return true;
}
