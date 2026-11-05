// SPDX-License-Identifier: BSD-2-Clause-Patent
// X910: the production write path (RootCommands.h hostStoreOpen/hostLogOpen/hostWrite4k) with a device fixture that
// completes every command. Proves that no WRITE(10) is built before the layout arms writes, that only the fixed iOS 27
// Data and log regions can be opened, and that no write outside an open window reaches the controller.
#include "RootCommandsBridge.cpp"
#include <array>
#include <vector>
#include <initializer_list>
using namespace x910;

static std::array<uint8_t, kDmaBytes> device;
static std::array<uint32_t, 64> registers;
static uint64_t now;
static std::vector<uint64_t> written;   // LBA of every WRITE(10) that reached the doorbell
static unsigned doorbells;

static uint64_t io (unsigned op, uint64_t address, uint64_t value, void *bytes)
{
  if (op == 0) return registers.at (address / 4);
  if (op == 1) {
    if (address == 0x20) registers[address / 4] &= ~uint32_t (value);
    else registers.at (address / 4) = uint32_t (value);
    if (address == 0x58) {
      ++doorbells;
      registers[0x58 / 4] = 0;
      uint8_t *cmd = device.data () + kUcdOffset, *rsp = cmd + kRspOffset;
      if (cmd[0] == 1 && cmd[16] == 0x2a)
        written.push_back ((uint64_t (cmd[18]) << 24) | (uint64_t (cmd[19]) << 16) | (uint64_t (cmd[20]) << 8) | cmd[21]);
      std::fill (rsp, rsp + 512, 0);
      *reinterpret_cast<uint32_t *> (device.data () + 8) = 0;
      memcpy (rsp, cmd, 32); rsp[0] = cmd[0] + 0x20; rsp[1] = 0;
      if (cmd[0] == 1) putBe32 (rsp + 12, 0);
    }
  }
  if (op == 2 || op == 3) {
    auto at = device.data () + (address - gHost.phys);
    if (op == 2) memcpy (at, bytes, value); else memcpy (bytes, at, value);
  }
  if (op == 4) return now;
  if (op == 5) now += value;
  return 0;
}

static void reset ()
{
  device.fill (0); registers.fill (0); now = 0; written.clear (); doorbells = 0;
  registers[0x34 / 4] = 1; registers[0x30 / 4] = 15; registers[0x60 / 4] = 1;
  ufs_test_reset (io, 0x0bda60000ULL);
}

int main ()
{
  static uint8_t block[4096 * 32];
  const uint64_t dataBlocks = 1 + 128 + 4194304, data = data27FirstLba ();
  const uint64_t exportFirst = export27FirstLba (), logBlocks = 65536 + 8192;
  uint64_t first = 0, logFirst = 0, exp = 0;

  // The planners NativeUfs uses for native_ufs_store_open / native_ufs_log_open.
  assert (!planData27 (kPartitionFirstLba, kPartitionLastLba, dataBlocks, &first) && first == data);
  assert (planData27 (kPartitionFirstLba, kPartitionLastLba, data27MaxBlocks () + 1, &first));
  assert (planData27 (kPartitionFirstLba, kPartitionLastLba, 0, &first));
  assert (planData27 (8, kPartitionFirstLba - 1, dataBlocks, &first));           // Android userdata's bounds
  assert (planData27 (kPartitionFirstLba + 1, kPartitionLastLba, 1, &first));
  assert (!planLog27 (kPartitionFirstLba, kPartitionLastLba, 65536, 8192, &exp, &logFirst) && exp == exportFirst &&
          logFirst == exportFirst + 65536);
  assert (planLog27 (kPartitionFirstLba, kPartitionLastLba, 65536 * 2, 8192, &exp, &logFirst));
  assert (planLog27 (8, kPartitionFirstLba - 1, 65536, 8192, &exp, &logFirst));
  printf ("data27 first LBA %llu (%llu blocks max), export27 %llu, log27 %llu\n", (unsigned long long) data,
          (unsigned long long) data27MaxBlocks (), (unsigned long long) exportFirst, (unsigned long long) logFirst);

  // Not armed (no verified ipadosroot): nothing opens, nothing is written, the controller is not touched.
  reset ();
  assert (!ufs_test_store_open (data, dataBlocks) && !ufs_test_log_open (exportFirst, logBlocks));
  assert (ufs_test_write (0, data, 1, block) == kIOReturnBadArgument && doorbells == 0);

  // Armed: only the exact fixed regions open.
  for (auto bad : std::initializer_list<std::pair<uint64_t, uint64_t>> {
         { kPartitionFirstLba, 1 },                                   // iOS 17 manifest
         { kPartitionFirstLba + 256, 1483785 },                      // iOS 17 OS window
         { kIos17DataFirstLba, 4194433 },                            // iOS 17 Data store
         { kPartitionLastLba + 1 - 262144 - dataBlocks, dataBlocks },  // upstream's place for this store (1 GiB reserve)
         { kPartitionLastLba + 1 - 8192 - 65536, 65536 + 8192 },     // upstream's log/export place
         { root27FirstLba (), 1 },                                    // iOS 27 manifest
         { data - 1, 2 }, { data, data27MaxBlocks () + 1 },           // Data region edges
         { exportFirst, 1 },                                          // a log-region window opened as Data
         { 8, 1000 }, { kPartitionLastLba + 1, 1 } }) {               // Android userdata, beyond the partition
    reset (); ufs_test_x910_arm (true);
    assert (!ufs_test_store_open (bad.first, bad.second));
  }
  for (auto bad : std::initializer_list<std::pair<uint64_t, uint64_t>> {
         { kPartitionLastLba + 1 - 8192 - 65536, 65536 + 8192 }, { exportFirst - 1, logBlocks }, { exportFirst, logBlocks + 1 },
         { data, logBlocks }, { kIos17DataFirstLba, 8192 } }) {
    reset (); ufs_test_x910_arm (true);
    assert (!ufs_test_log_open (bad.first, bad.second));
  }

  // The real windows: writes land only inside them; every other LBA is refused before any doorbell.
  reset (); ufs_test_x910_arm (true);
  assert (ufs_test_store_open (data, dataBlocks) && ufs_test_log_open (exportFirst, logBlocks));
  assert (ufs_test_write (0, data, 1, block) == kIOReturnSuccess);
  assert (ufs_test_write (0, data + dataBlocks - 32, 32, block) == kIOReturnSuccess);
  assert (ufs_test_write (0, exportFirst, 1, block) == kIOReturnSuccess);
  assert (ufs_test_write (0, exportFirst + logBlocks - 1, 1, block) == kIOReturnSuccess);
  assert (written.size () == 4 && doorbells == 4);
  const unsigned before = doorbells;
  for (uint64_t lba : { uint64_t (0), kPartitionFirstLba, kPartitionFirstLba + 2289407, kIos17DataFirstLba, kPartitionLastLba,
                        root27FirstLba (), root27LastLba (), data - 1, data + dataBlocks, exportFirst - 1, exportFirst + logBlocks,
                        uint64_t (8), uint64_t (0xffffffffULL) })
    assert (ufs_test_write (0, lba, 1, block) == kIOReturnBadArgument);
  assert (ufs_test_write (0, data + dataBlocks - 1, 2, block) == kIOReturnBadArgument);       // crosses the window end
  assert (ufs_test_write (1, data, 1, block) == kIOReturnBadArgument);                        // another LUN
  assert (doorbells == before && written.size () == 4);
  for (uint64_t lba : written) {
    const uint64_t offset = (lba - kPartitionFirstLba) * kBlock;
    assert (offset >= kIos17RootEnd && offset < kIos17DataStart && !overlaps (offset, kBlock, kRoot27Base, kRoot27Bytes));
  }
  // Disarmed again (a later layout failure): even an open window takes no write.
  ufs_test_x910_arm (false);
  assert (ufs_test_write (0, data, 1, block) == kIOReturnBadArgument && doorbells == before);
  puts ("PASS: X910 write path: unarmed refuses all, only the fixed 27 Data/log regions open, out-of-window writes never reach the controller");
}
