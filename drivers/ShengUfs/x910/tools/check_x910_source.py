#!/usr/bin/env python3
"""Static guard for the X910 ShengUfs fork, meant to run before every build (board script or CI).

Fails if the source could select Android userdata, place Data/log at the end of the partition, or build a WRITE(10)
outside hostWrite4k's checked path. Text checks only; the behaviour is proven by tests/X910*.cpp and RootLayout.cpp.
"""
from pathlib import Path
import re
import sys

root = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[2])
layout = (root / 'RootLayout.h').read_text()
commands = (root / 'RootCommands.h').read_text()
ufs = (root / 'NativeUfs.cpp').read_text()
x910 = (root / 'X910Layout.h').read_text()
failures = []


def need(condition, message):
    if not condition:
        failures.append(message)


need('wanted[] = "userdata"' not in layout and 'const char *const wanted = x910::kPartitionName;' in layout,
     'RootLayout.h must select x910::kPartitionName (ipadosroot) only')
need('x910::checkPartition (layout->partitionFirst, layout->partitionLast, partitionType)' in layout,
     'RootLayout.h must check the exact ipadosroot bounds and type')
need('kPartitionName[] = "ipadosroot"' in x910 and 'kPartitionFirstLba = 216293376' in x910 and
     'kPartitionLastLba = 249716479' in x910, 'X910Layout.h identity changed')
need('reserveBlocks' not in ufs and 'sheng-log-reserve"' not in ufs, 'end-of-partition reserve must stay removed')
need(not re.search(r'gStoreGeometry\.last\s*\+\s*1\s*-', ufs), 'no window may be computed from the partition end')
need('x910::planData27 (' in ufs and 'x910::planLog27 (' in ufs, 'store/log must use the fixed X910 windows')
need('storeMode () != 2) reason = "X910 log needs sheng-data-persist=2"' in ufs, 'the log must require sheng-data-persist=2')
need('storeMode () == 2 && !hostStoreOpen' in ufs and 'if (storeMode () != 2 || !gStoreRegionBlocks' in ufs,
     'store writes must require sheng-data-persist=2')
need(commands.count('!x910WriteAllowed (lba, blocks)') == 1, 'hostWrite4k must check every WRITE(10) against the X910 regions')
need(commands.count('if (!gX910WritesArmed || x910::checkWriteLbas (first, blocks, x910::Region::Data27)) return false;') == 1 and
     commands.count('if (!gX910WritesArmed || x910::checkWriteLbas (first, blocks, x910::Region::Log27)) return false;') == 1,
     'window opens must be armed and confined')
# Direction 1 (host -> device) data transfers: only hostWrite4k builds one.
direction_one = [m.start() for m in re.finditer(r'hostScsiDir \([^;]*?, 1, ', commands + ufs)]
need(len(direction_one) == 1, f'exactly one data-out command builder expected, found {len(direction_one)}')
need(ufs.count('gX910WritesArmed =') == 1, 'writes are armed in exactly one place (startRoot)')
need('0x2a' not in ufs, 'NativeUfs.cpp must not build its own WRITE(10)')
if failures:
    print('X910 source check FAILED:\n  ' + '\n  '.join(failures))
    sys.exit(1)
print('X910 source check passed:', root)
