"""Unpack the iPadOS 27 diagnostic/cache export of a sheng log run read from TWRP (read only).

Usage: x910_log27_export.py <log.bin (8192 blocks at LBA 233136128)> <export.bin (65536 blocks at LBA 233070592)> <run dir>
The log header (read-sheng-log.py layout) names export_first/export_bytes and diag_first/diag_bytes, block offsets inside the
export region, which lies export_below blocks under the log window (X910: ipadosroot + 64 GiB). Unpacks with read-sheng-log.py's
unpack_export (files + manifest.json).
"""
import importlib.util
from pathlib import Path
import sys

READER = Path.home() / 'x910-build/27/UniXNU-sheng-ipados27/scripts/read-sheng-log.py'
spec = importlib.util.spec_from_file_location('read_sheng_log', READER)
reader = importlib.util.module_from_spec(spec)
sys.argv, args = [str(READER)], sys.argv[1:]
spec.loader.exec_module(reader)
log, export, run = Path(args[0]).read_bytes(), Path(args[1]).read_bytes(), Path(args[2])
h = reader.header(log)
assert h['first_lba'] == 233136128 and h['export_below'] == 65536 and len(export) == 65536 * 4096, h
run.mkdir(parents=True, exist_ok=True)
for name in ('export', 'diag'):
    first, size = h[f'{name}_first'], h[f'{name}_bytes']
    print(name, 'first', first, 'bytes', size)
    if size:
        reader.unpack_export(export[first * 4096:first * 4096 + size], run, name)
