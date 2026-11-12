"""Instrument the first genuine EL0 Mach trap; never substitute an exec result."""
import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho, backed_offset
from inspect_xnu_candidate import inspect


def sha(b):
    return hashlib.sha256(b).hexdigest()


def branch(pc, target):
    delta = target - pc
    if delta % 4 or not -(1 << 27) <= delta < (1 << 27):
        raise ValueError('Branch out of range')
    return 0x14000000 | ((delta // 4) & 0x3ffffff)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--original', type=Path, required=True, help='Unmodified CI source Mach-O')
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--ignition-screen', action='store_true', help='Stop visibly only when original libignition writes its banner')
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    data = bytearray((a.candidate / 'kernel.macho').read_bytes())
    manifest = json.loads((a.candidate / 'manifest.json').read_text())
    q = json.loads((a.candidate / ('qemu-restore-panic/result.json' if a.ignition_screen else 'qemu-exec-trace-novmm/result.json')).read_text())
    audit = json.loads((a.candidate / 'pmgr-abi-audit.json').read_text())
    if not (q.get('apple_userland_executed') and q.get('no_vmm_present') and not q.get('panicked')
            and audit.get('passed') and audit['kernel_sha256'] == q['kernel_sha256'] == sha(data)):
        raise ValueError('Require exact final PMGR audit and genuine no-VMM EL0 observation')
    original = a.original.read_bytes()
    if sha(original) != manifest['source_sha256']:
        raise ValueError('Wrong unmodified CI source')
    image, source = macho(data), macho(original)
    names = {p[2]: int(p[0], 16) for line in subprocess.check_output(
        ['llvm-nm-22', '--defined-only', a.candidate / 'kernel.macho'], text=True).splitlines()
        if len(p := line.split()) == 3}
    entry = int(inspect(data)['entry_va'], 16)
    cave = entry + 0x78
    restored = []
    # Release the two obsolete colour-probe caves, retaining the panic renderer
    # at entry+0x138. Restore each intercepted instruction from immutable CI bytes.
    for destination in (cave, cave + 0x60):
        sites = []
        for segment in image['segments']:
            if segment['name'] != '__TEXT_EXEC':
                continue
            start = backed_offset(image['segments'], segment['va'], segment['filesize'], len(data))
            for off in range(0, segment['filesize'] - 3, 4):
                pc = segment['va'] + off
                if struct.unpack_from('<I', data, start + off)[0] == branch(pc, destination):
                    sites.append(pc)
        if len(sites) != 1:
            raise ValueError('Expected exactly one colour-probe branch')
        pc = sites[0]
        at = backed_offset(image['segments'], pc, 4, len(data))
        old = backed_offset(source['segments'], pc, 4, len(original))
        data[at:at+4] = original[old:old+4]
        restored.append(hex(pc))
    at = backed_offset(image['segments'], cave, 0xc0, len(data))
    old = backed_offset(source['segments'], cave, 0xc0, len(original))
    if any(word not in (0, 0xd503201f) for word in struct.unpack_from('<48I', original, old)):
        raise ValueError('Original entry padding must contain only zero/NOP words')
    data[at:at+0xc0] = bytes(0xc0)
    site = names['__bcopyin' if a.ignition_screen else '_mach_syscall']
    site_at = backed_offset(image['segments'], site, 4, len(data))
    displaced = struct.unpack_from('<I', data, site_at)[0]
    # Only a position-independent stack frame instruction may be displaced.
    if displaced & 0xffc003ff != 0xd10003ff and displaced & 0xffc003e0 != 0xa98003e0:
        raise ValueError(f'Unreviewed mach_syscall prologue: {displaced:#x}')
    init_site = names['_load_init_program_at_path']
    init_at = backed_offset(image['segments'], init_site, 4, len(data))
    init_displaced = struct.unpack_from('<I', data, init_at)[0]
    if init_displaced & 0xffc003ff != 0xd10003ff and init_displaced & 0xffc003e0 != 0xa98003e0:
        raise ValueError('Unreviewed init path prologue')
    asm = f'''.text
.global _start, gate_success, gate_smc
_start:
  ldr w9, [x0]
  cmp w9, #21
  b.ne fallthrough
  ldr w9, [x0, #0x110]
  tst w9, #31
  b.ne fallthrough
  ldr x9, [x0, #0x108]
  cbz x9, fallthrough
  tbnz x9, #63, fallthrough
  adrp x9, aes_state
  ldr x9, [x9, :lo12:aes_state]
  mov x10, #1
  movk x10, #1, lsl #32
  cmp x9, x10
  b.ne fallthrough
  adrp x9, tc_loaded
  ldrb w9, [x9, :lo12:tc_loaded]
  cbz w9, fallthrough
gate_success:
  mrs x9, cntpct_el0
  ldr x10, delay
  add x10, x9, x10
wait:
  isb
  mrs x9, cntpct_el0
  cmp x9, x10
  b.lo wait
  mov w0, #9
  movk w0, #0x8400, lsl #16
  mov x1, xzr
  mov x2, xzr
  mov x3, xzr
gate_smc:
  smc #0
  b .
fallthrough:
  .inst {displaced:#x}
  b resume
.balign 8
delay: .quad 115200000
'''
    if a.ignition_screen:
        if not manifest.get('native_pan') or q.get('observer_error') or q.get('pan_permission_abort_observed') or q.get('unix_syscalls_observed',0)<16:
            raise ValueError('Require actual PAN continuation into original user writes')
        asm=f""".text
.global _start, gate_success, gate_init
_start:
  cmp x2, #16
  b.lo fallthrough
  tbnz x0, #63, fallthrough
  and x9, x0, #0xfff
  cmp x9, #0xff0
  b.hi fallthrough
  at s1e1r, x0
  isb
  mrs x9, par_el1
  tbnz x9, #0, fallthrough
  ldr x9, [x0]
  ldr x10, prefix
  cmp x9, x10
  b.ne fallthrough
  ldr x9, [x0, #8]
  ldr x10, prefix+8
  cmp x9, x10
  b.ne fallthrough
gate_success:
  adr x0, message
  b screen_entry
fallthrough:
  .inst {displaced:#x}
  b resume
gate_init:
  adrp x9, vinfo+16
  ldr x9, [x9, :lo12:vinfo+16]
  cbz x9, fallthrough
  ldr x10, yellow
  mov x11, #32768
1:
  str x10, [x9], #8
  subs x11, x11, #1
  b.ne 1b
  dsb sy
  .inst {init_displaced:#x}
  b init_resume
.balign 8
prefix: .quad 0x6c7070612e6d6f63, 0x616c2e6370782e65
yellow: .quad 0x00ffff0000ffff00
message: .asciz \"X910 LAUNCHD\"
"""
    (a.out / 'gate.S').write_text(asm)
    subprocess.run(['clang-22', '--target=aarch64-none-elf', '-c', a.out/'gate.S', '-o', a.out/'gate.o'], check=True)
    subprocess.run(['ld.lld-22', f'-Ttext={cave:#x}', '--entry=_start',
                    f"--defsym=observation={names['_sheng_pmgr_observation']:#x}",
                    f"--defsym=aes_state={names['_native_aes_kat_status']:#x}",
                    f"--defsym=vinfo={names['_vinfo']:#x}",
                    f"--defsym=tc_loaded={names['_trust_cache_static_loaded']:#x}",
                    f'--defsym=init_resume={init_site+4:#x}', f'--defsym=resume={site+4:#x}', f'--defsym=screen_entry={entry+0x138:#x}', a.out/'gate.o', '-o', a.out/'gate.elf'], check=True)
    subprocess.run(['llvm-objcopy-22', '-O', 'binary', a.out/'gate.elf', a.out/'gate.bin'], check=True)
    gate = (a.out/'gate.bin').read_bytes()
    if len(gate) > 0xc0:
        raise ValueError('Gate overlaps retained panic renderer')
    data[at:at+len(gate)] = gate
    struct.pack_into('<I', data, site_at, branch(site, cave))
    gate_labels = {r[2]:int(r[0],16) for line in subprocess.check_output(['llvm-nm-22',a.out/'gate.elf'],text=True).splitlines() if len(r:=line.split())==3}
    struct.pack_into('<I', data, init_at, branch(init_site, gate_labels['gate_init']))
    kernel = a.out/'kernel.macho'
    kernel.write_bytes(data)
    if not manifest.get('native_aes'):
        raise ValueError('Completion requires compiled native AES/prelinked crypto profile')
    final = kernel.read_bytes()
    report = json.loads((a.candidate/'kernel.json').read_text())
    for module, digest in report['original_executable_sha256'].items():
        e = next(e for e in report['extents'] if e['module'] == module and e['segment'] == '__TEXT_EXEC')
        off = backed_offset(image['segments'], e['va'], e['size'], len(final))
        if sha(final[off:off+e['size']]) != digest:
            raise ValueError('Apple executable changed: ' + module)
    labels = {p[2]: int(p[0], 16) for line in subprocess.check_output(
        ['llvm-nm-22', a.out/'gate.elf'], text=True).splitlines() if len(p := line.split()) == 3}
    for file in ('kernel.macho.adt', 'kernel.macho.trustcache', 'restore-apfs.img'):
        shutil.copyfile(a.candidate/file, a.out/file)
    report['candidate_sha256'] = sha(final)
    (a.out/'kernel.json').write_text(json.dumps(report, indent=2)+'\n')
    manifest.update(kernel_sha256=sha(final), reset_probe_installed=True, reset_delay_seconds=6,
                    reset_after='genuine EL0 SVC at mach_syscall', gate_success_va=labels['gate_success'],
                    gate_smc_va=labels.get('gate_smc'), gate_cave_va=cave, restored_colour_sites=restored,
                    blue_probe=False, magenta_probe=False, apple_userland_executed=False,
                    kind='First EL0 Mach trap checkpoint; physical execution unproven')
    if a.ignition_screen:
        manifest.update(reset_probe_installed=False, reset_delay_seconds=None, reset_after=None,
                        ignition_screen_checkpoint=True, launchd_prefix_checkpoint=True, init_yellow_marker=True, marker_init_va=labels['gate_init'], screen_park_va=entry+0x148,
                        kind='Original launchd prefix checkpoint plus earlier init exec marker; not an OS desktop')
    (a.out/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    (a.out/'validation.json').write_text(json.dumps(inspect(final), indent=2)+'\n')
    print(json.dumps({k: manifest[k] for k in ('kernel_sha256','gate_success_va','gate_smc_va')}, indent=2))


if __name__ == '__main__':
    main()
