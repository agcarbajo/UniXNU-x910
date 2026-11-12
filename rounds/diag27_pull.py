#!/usr/bin/env python3
"""Read the kernel's diagnostic export (sheng-gpu-trace=1 / sheng-diag=1: gpu.trace.bin, kernel.latency.bin, ...) of the last iPadOS 27
boot from TWRP, read only, and unpack it with read-sheng-log.py's unpack_export into OUT/diag/.

The X910 log window is at absolute LBA first_lba of /dev/block/sda (log.bin of x910_log27_pull.py holds its header); the export region
ends export_below blocks below it, and the diagnostic blob sits at block diag_first of that region, diag_bytes long.
Usage: diag27_pull.py LOG.bin OUT"""
import hashlib, importlib.util, subprocess, sys
from pathlib import Path

READER = Path.home() / 'x910-build/27/UniXNU-sheng-ipados27/scripts/read-sheng-log.py'
SERIAL = __import__('os').environ['X910_ADB_SERIAL']
spec = importlib.util.spec_from_file_location('reader', READER); reader = importlib.util.module_from_spec(spec); spec.loader.exec_module(reader)

log, out = Path(sys.argv[1]), Path(sys.argv[2])
h = reader.header(log.read_bytes())
if not h.get('diag_bytes') or not h.get('export_below'):
    raise SystemExit('no diagnostic export in this boot: diag_bytes=%s export_below=%s' % (h.get('diag_bytes'), h.get('export_below')))
blocks = (h['diag_bytes'] + 4095) // 4096
lba = h['first_lba'] - h['export_below'] + h['diag_first']
assert lba > 0 and blocks < 1 << 20
def sh(cmd): return subprocess.run(['adb', '-s', SERIAL, 'shell', cmd], check=True, capture_output=True, text=True, timeout=600).stdout
assert sh('getprop ro.twrp.version').strip(), 'not in TWRP'
digest = sh(f'dd if=/dev/block/sda of=/tmp/diag27.bin bs=4096 skip={lba} count={blocks} 2>/dev/null; sha256sum /tmp/diag27.bin').split()[0]
out.mkdir(parents=True, exist_ok=True)
subprocess.run(['adb', '-s', SERIAL, 'pull', '/tmp/diag27.bin', str(out / 'diag-raw.bin')], check=True, capture_output=True)
sh('rm -f /tmp/diag27.bin')
blob = (out / 'diag-raw.bin').read_bytes()
assert hashlib.sha256(blob).hexdigest() == digest, 'pulled region differs'
reader.unpack_export(blob[:h['diag_bytes']], out, 'diag')
print('diag export', h['diag_bytes'], 'bytes at LBA', lba, '->', out / 'diag')
