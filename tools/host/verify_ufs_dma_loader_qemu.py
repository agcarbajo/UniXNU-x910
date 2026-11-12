"""QEMU check of the DarwinBoot UFS-DMA loader: the launchd-prefix verifier, with /chosen/memory-map/X910UfsDma added.

Passes only if the loader reports a 256 KiB block below 4 GiB and the unchanged kernel still reaches the verified
original launchd screen. QEMU has no UFS controller; this qualifies the loader/ADT path, not UFS DMA itself.
"""
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from prepare_ramdisk_root_adt import add_memory_map_placeholder
text = (ROOT/'tools/verify_launchd_prefix_qemu.py').read_text()
old = "(payload / 'kernel.macho.adt').write_bytes(encode(tree))"
assert text.count(old) == 1
text = text.replace(old, "(payload / 'kernel.macho.adt').write_bytes(add_memory_map_placeholder(encode(tree), 'X910UfsDma'))")
exec(compile(text, str(ROOT/'tools/verify_launchd_prefix_qemu.py'), 'exec'), {'__name__': '__main__', '__file__': str(ROOT/'tools/verify_launchd_prefix_qemu.py'), 'add_memory_map_placeholder': add_memory_map_placeholder})
