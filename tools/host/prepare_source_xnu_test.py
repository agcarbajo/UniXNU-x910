#!/usr/bin/env python3
"""Qualify a source-built Darwin 23 kernel and instrument only a local copy."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import struct
import sys
import tempfile

from inspect_xnu_candidate import inspect

ROOT=Path(__file__).resolve().parents[1]


def skip_checkpoint_callee(candidate,geometry,nm,output):
    """Convert the checked stage-4 probe to a delayed stop BEFORE its call."""
    names={p[2]:int(p[0],16) for line in subprocess.check_output(
        [nm,'--defined-only',candidate],text=True).splitlines() if len(p:=line.split())==3}
    cave=int(geometry['entry_va'],16)+0x198
    callee=names['_PE_create_console']
    seg=next(s for s in geometry['segments'] if s['base']<=cave<s['base']+s['file_bytes'])
    offset=seg['file_offset']+cave-seg['base']
    delta=callee-cave
    if delta%4 or not -(1<<27)<=delta<(1<<27):raise ValueError('Callee out of range')
    data=bytearray(candidate.read_bytes())
    expected=0x94000000|((delta//4)&0x3ffffff)
    if struct.unpack_from('<I',data,offset)[0]!=expected:
        raise ValueError('Expected original console BL in stage-4 checkpoint')
    struct.pack_into('<I',data,offset,0xd503201f)
    candidate.write_bytes(data)
    (output/'before-console-checkpoint.json').write_text(json.dumps(dict(
        cave_va=hex(cave),skipped_callee='_PE_create_console',callee_va=hex(callee),
        replaces='BL with NOP in terminating diagnostic cave only',delay_seconds=6),indent=2)+'\n')


def patch_kprintf_return(candidate, geometry, nm, output, env):
    """Stop at the verified final RET, after the output pointer store/epilogue."""
    names={p[2]:int(p[0],16) for line in subprocess.check_output(
        [nm,'--defined-only',candidate],text=True).splitlines() if len(p:=line.split())==3}
    start=names['_PE_init_kprintf']
    end=min(va for va in names.values() if va>start)
    if not 0<end-start<=0x80:raise ValueError('Unexpected KPRINTF initializer bounds')
    def offset(va):
        seg=next(s for s in geometry['segments'] if s['base']<=va<s['base']+s['file_bytes'])
        return seg['file_offset']+va-seg['base']
    data=bytearray(candidate.read_bytes())
    word=lambda va:struct.unpack_from('<I',data,offset(va))[0]
    returns=[va for va in range(start,end,4) if word(va)==0xd65f03c0]
    if returns!=[end-4] or word(end-8)!=0xa8c17bfd or word(end-12)!=0xf9030d28:
        raise ValueError('Require output-pointer store, restored frame/link registers and one final RET')
    site=returns[0];cave=int(geometry['entry_va'],16)+0x138
    if any(data[offset(cave):offset(cave)+0x60]):raise ValueError('Return checkpoint cave occupied')
    source='''.text
.global _start
_start:
  mrs x1, cntpct_el0
  ldr x2, =115200000
  add x2, x1, x2
1:
  isb
  mrs x1, cntpct_el0
  cmp x1, x2
  b.lo 1b
  movz w0, #9
  movk w0, #0x8400, lsl #16
  mov x1, xzr
  mov x2, xzr
  mov x3, xzr
  smc #0
2:
  wfe
  b 2b
.ltorg
'''
    with tempfile.TemporaryDirectory() as work:
        work=Path(work);(work/'probe.S').write_text(source)
        subprocess.run(['clang','--target=aarch64-none-elf','-c',work/'probe.S','-o',work/'probe.o'],check=True,env=env)
        subprocess.run(['ld.lld',f'-Ttext={cave:#x}','-e','_start',work/'probe.o','-o',work/'probe.elf'],check=True,env=env)
        subprocess.run(['llvm-objcopy','-O','binary',work/'probe.elf',work/'probe.bin'],check=True,env=env)
        code=(work/'probe.bin').read_bytes()
    if len(code)>0x60:raise ValueError('Return checkpoint exceeds checked padding')
    delta=cave-site
    if delta%4 or not -(1<<27)<=delta<(1<<27):raise ValueError('Return branch out of range')
    data[offset(cave):offset(cave)+len(code)]=code
    struct.pack_into('<I',data,offset(site),0x14000000|((delta//4)&0x3ffffff))
    candidate.write_bytes(data)
    (output/'return-checkpoint.json').write_text(json.dumps(dict(function='_PE_init_kprintf',
        site_va=hex(site),cave_va=hex(cave),original_instruction='ret',
        frame_restored=True,checkpoint_before_return=True,bytes=len(code),delay_seconds=6),indent=2)+'\n')


def digest(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def normalize_alignment_padding(candidate, geometry, nm, output):
    # Apple clang emits architectural NOPs for this unconditional-branch-over
    # alignment gap; the upstream instrumentation expects zero padding.
    # Require the whole gap to be NOPs and bounded by real kernel symbols.
    names={p[2]:int(p[0],16) for line in subprocess.check_output(
        [nm,'--defined-only',candidate],text=True).splitlines() if len(p:=line.split())==3}
    entry=int(geometry['entry_va'],16)
    begin=entry+0x78;end=(entry&~0xfff)+0xff0
    if names.get('__start')!=entry or names.get('_LowExceptionVectorBase')!=end+16:
        raise ValueError('Unexpected entry/alignment/vector boundaries')
    if any(begin<=address<end for address in names.values()):
        raise ValueError('Named code/data inside proposed instrumentation padding')
    segment=next(s for s in geometry['segments'] if s['base']<=begin and end<=s['base']+s['file_bytes'])
    offset=segment['file_offset']+begin-segment['base']
    data=bytearray(candidate.read_bytes());old=bytes(data[offset:offset+end-begin])
    expected=struct.pack('<I',0xd503201f)*((end-begin)//4)
    if old!=expected:raise ValueError('Alignment gap is not entirely architectural NOPs')
    data[offset:offset+len(old)]=bytes(len(old))
    candidate.write_bytes(data)
    (output/'alignment-padding.json').write_text(json.dumps(dict(
        start_va=hex(begin),end_va=hex(end),bytes=len(old),original_padding_sha256=hashlib.sha256(old).hexdigest(),
        no_symbols_inside=True,unconditional_entry_branch_skips_gap=True),indent=2)+'\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prelinked-crypto',action='store_true',help='Source profile omits source-only crypto initializer; original provider will be prelinked')
    parser.add_argument('--artifact',type=Path,required=True)
    parser.add_argument('--ci-run',type=int,default=39499834282)
    parser.add_argument('--mode',choices=['console','mmu-reset','platform-reset','vm-reset','console-reset','kprintf-reset','serial-reset','kprintf-inner-reset','kprintf-return-reset','console-before-reset','kalloc-fixed-reset','vm-bootstrap-reset','clock-bootstrap-reset','thread-bootstrap-reset','first-thread-reset','scheduler-reset','iokit-reset','interrupts-reset','startup-complete-reset','pre-bsd-reset','bsd-services-reset','ramdisk-root-reset','apfs-load-reset','apfs-mount-reset'],default='console')
    parser.add_argument('--output',type=Path)
    options=parser.parse_args()
    reset_after={'platform-reset':'_PE_init_platform','vm-reset':'_arm_vm_init',
                 'console-reset':'_PE_init_printf',
                 'kprintf-reset':'_kernel_startup_initialize_upto',
                 'serial-reset':'_serial_init','kprintf-inner-reset':'_serial_init',
                 'console-before-reset':'_PE_create_console',
                 'kalloc-fixed-reset':'_kalloc_type_view_init_fixed',
                 'vm-bootstrap-reset':'_vm_mem_bootstrap',
                 'clock-bootstrap-reset':'_clock_init',
                 'thread-bootstrap-reset':'_thread_init',
                 'first-thread-reset':'_thread_deallocate',
                 'scheduler-reset':'_sched_startup',
                 'iokit-reset':'_PE_init_iokit',
                 'interrupts-reset':'_ml_set_interrupts_enabled',
                 'startup-complete-reset':'_OSKextRemoveKextBootstrap',
                 'pre-bsd-reset':'_kperf_init_early',
                 'bsd-services-reset':'_inittodr',
                 'ramdisk-root-reset':'_IOFindBSDRoot',
                 'apfs-load-reset':'_native_apfs_probe_checkpoint',
                 'apfs-mount-reset':'_vfs_mountroot'}.get(options.mode)
    reset_function='_PE_init_kprintf' if options.mode=='kprintf-inner-reset' else '_arm_init'
    if options.mode=='kalloc-fixed-reset':reset_function='_kalloc_init'
    if options.mode in ('vm-bootstrap-reset','clock-bootstrap-reset','thread-bootstrap-reset','first-thread-reset'):reset_function='_kernel_bootstrap'
    if options.mode in ('scheduler-reset','iokit-reset','interrupts-reset','startup-complete-reset','pre-bsd-reset','bsd-services-reset','ramdisk-root-reset','apfs-load-reset','apfs-mount-reset'):reset_function='_kernel_bootstrap_thread'
    if options.mode in ('bsd-services-reset','ramdisk-root-reset','apfs-load-reset','apfs-mount-reset'):reset_function='_bsd_init'
    panic_reset_modes=('kalloc-fixed-reset','vm-bootstrap-reset','clock-bootstrap-reset','thread-bootstrap-reset','first-thread-reset','scheduler-reset','iokit-reset','interrupts-reset','startup-complete-reset','pre-bsd-reset','bsd-services-reset','ramdisk-root-reset','apfs-load-reset','apfs-mount-reset')
    original=options.artifact/'kernel.source.arm64.macho'
    report=json.loads((options.artifact/'source-build-report.json').read_text())
    if report.get('result')!='BUILT' or report.get('kernel_sha256')!=digest(original):
        raise ValueError('CI source-kernel hash/result mismatch')
    if report['references']['xnu']!='d8b80295118ef25ac3a784134bcf95cd8e88109f':
        raise ValueError('Expected XNU 10063.141.1')
    # NativeUfs is accepted only in the X910 build that selects the dedicated ipadosroot partition.
    if report.get('native_ufs') and report.get('native_ufs_partition')!='ipadosroot':
        raise ValueError('NativeUfs must select ipadosroot, never Android userdata')
    if any(report.get(key) for key in ('prelink','ipsw_downloaded')):
        raise ValueError('Only the reviewed source-only bootstrap build is accepted')
    # From C33 the CI links sheng's NativeAdreno kernel stage, inert unless sheng-gpu-power is given; nothing else GPU-related.
    if report.get('gpu') not in (False, None, 'NativeAdreno kernel stage, default off'):
        raise ValueError('Only the reviewed default-off NativeAdreno kernel stage is accepted')
    output=options.output or ROOT/'artifacts/xnu-first-boot'
    output.mkdir(parents=True,exist_ok=True)
    tools=output/'llvm-bin';tools.mkdir(exist_ok=True)
    for name in ('clang','ld.lld','llvm-objcopy','llvm-nm','llvm-size','llvm-readelf'):
        target=shutil.which(name+'-22')
        if not target:raise ValueError('LLVM 22 missing: '+name)
        link=tools/name
        if not link.exists():link.symlink_to(target)
    env=dict(os.environ,PATH=str(tools)+os.pathsep+os.environ['PATH'],
             UNIXNU_UEFI=os.environ.get('X910_UNIXNU_UEFI','/home/agcar/unixnu-gts9u-20261022'))
    geometry=inspect(original.read_bytes())
    subprocess.run([sys.executable,ROOT/'tools/inspect_xnu_candidate.py',original,
                    '--output',output/'source-validation.json','--llvm-nm',tools/'llvm-nm'],check=True,env=env)
    candidate=output/'kernel.macho'
    shutil.copyfile(original,candidate)
    normalize_alignment_padding(candidate,geometry,tools/'llvm-nm',output)
    patcher=ROOT/'sources/UniXNU-sheng/scripts/patch-xnu-entry-probe.py'
    if options.mode in panic_reset_modes:
        # Share the former magenta cave with stage 4; the unchanged panic
        # renderer still fits at its previously qualified address. Keep the
        # upstream script immutable and retain this narrowly adapted copy.
        script=patcher.read_text()
        replacements={
            "4: 0xFFFFFFF00B9D0620}": "4: 0xFFFFFFF00B9D0560}",
            "sites = [(ENTRY_VA, 1, {'target': START_FIRST_CPU}),\n             (MMU_ENABLE_VA, 2, {'target': MMU_ENABLE_VA + 4})]":
                "sites = [(ENTRY_VA, 1, {'target': START_FIRST_CPU})]",
            "ROOT = Path(__file__).resolve().parents[1]": "ROOT = Path("+repr(str(patcher.parent.parent))+")",
            "stage 1 blue bar, stage 2 magenta bar, {description}":
                "entry blue bar; no magenta probe, {description}",
        }
        for old,new in replacements.items():
            if script.count(old)!=1:raise ValueError('Upstream probe context changed: '+old)
            script=script.replace(old,new)
        patcher=output/'patch-kalloc-probe.py';patcher.write_text(script)
    elif options.mode=='console':
        # X910: the panic screen stopped the tablet for good (2026-11-02, V14 and a shutdown panic), so the hook that returns to TWRP
        # never ran: panic() and panic_trap_to_debugger branch to the screen at their first instruction. In an adapted copy, the
        # screen keeps the text up for 30 s and then asks PSCI for SYSTEM_RESET; with misc armed that restart lands in TWRP. The room
        # for it is the magenta MMU cave, as in the checkpoint modes above (the bar was only an early-boot diagnostic).
        screen=(patcher.parent/'xnu-panic-screen.c').read_text()
        stop='  mark[0] = 0xC0FFEE11u;\n  mark[1] = 0x5CEEDA7Au;\n  __asm__ volatile ("dsb sy");\n  park ();\n'
        reset=stop.replace('  park ();\n','''  {
    u64 f, start, now;
    __asm__ volatile ("mrs %0, cntfrq_el0" : "=r" (f));
    if (!f) f = 19200000;
    __asm__ volatile ("isb\\n\\tmrs %0, cntvct_el0" : "=r" (start));
    do {
      __asm__ volatile ("isb\\n\\tmrs %0, cntvct_el0" : "=r" (now));
    } while (now - start < 30 * f);
#ifdef PANIC_NOTE
    {
      const u64 *a = args;
      ((void (*) (const char *, const u64 **))PANIC_NOTE) (fmt, &a);
    }
#endif
    register u64 x0 __asm__ ("x0") = 0x84000009UL;
    __asm__ volatile ("smc #0" : "+r" (x0) :: "x1", "x2", "x3", "memory");
  }
  park ();
''')
        if screen.count(stop)!=1:raise ValueError('Upstream panic screen end changed')
        # The message alone did not say who freed a page still mapped or released a vnode once too often (2026-11-02): the translation
        # registers give way to the caller chain. "at=" is where this code runs, so at minus its link address is the kernel's slide, and
        # each return address minus the slide is found in the candidate's symbols. Only 16-byte aligned frames inside the kernel's half
        # of the address space are followed, so a bad frame ends the walk instead of faulting.
        registers=('    u64 tcr, sctlr;\n    __asm__ volatile ("mrs %0, tcr_el1" : "=r" (tcr));\n    __asm__ volatile ("mrs %0, sctlr_el1" : "=r" (sctlr));\n'
                   '    hex (&g, "\\nTCR=", tcr);\n    hex (&g, "\\nSCTLR=", sctlr);\n')
        chain='''    const u64 *fp = (const u64 *)__builtin_frame_address (0);
    hex (&g, "\\nat=", (u64)&panic_screen_main);
    for (int i = 0; i < 10 && fp && !((u64)fp & 15) && ((u64)fp >> 48) == 0xffff; i++) {
      hex (&g, " ", fp[1]);
      fp = (const u64 *)fp[0];
    }
'''
        if screen.count(registers)!=1:raise ValueError('Upstream panic screen registers changed')
        screen=screen.replace(registers,chain)
        (output/'xnu-panic-screen-reset.c').write_text(screen.replace(stop,reset))
        script=patcher.read_text()
        replacements={
            "sites = [(ENTRY_VA, 1, {'target': START_FIRST_CPU}),\n             (MMU_ENABLE_VA, 2, {'target': MMU_ENABLE_VA + 4})]":
                "sites = [(ENTRY_VA, 1, {'target': START_FIRST_CPU})]",
            "ROOT = Path(__file__).resolve().parents[1]": "ROOT = Path("+repr(str(patcher.parent.parent))+")",
            "assemble_c(ROOT / 'scripts/xnu-panic-screen.c',": "assemble_c("+repr(str((output/'xnu-panic-screen-reset.c').resolve()))+",",
            "stage 1 blue bar, stage 2 magenta bar, {description}":
                "entry blue bar; no magenta probe, {description}, reset 30 s after a panic",
            # NativeUfs's panic note (x910-native-ufs-return.py), when the kernel has it: after the 30 s the screen hands it the message, and
            # with the unattended return armed it writes the text, the caller chain and the mounts to misc and resets; otherwise it returns.
            "    text = symbols.get('_boot_progress_panic_text')\n":
                "    note = symbols.get('_native_ufs_panic_note')\n"
                "    if note is not None:\n"
                "        if note % 4 or not any(base <= note < base + size for base, size, _, _ in SEGMENTS):\n"
                "            raise SystemExit('Invalid _native_ufs_panic_note')\n"
                "        definitions.append(f'-DPANIC_NOTE={note:#x}UL')\n"
                "    text = symbols.get('_boot_progress_panic_text')\n",
        }
        for old,new in replacements.items():
            if script.count(old)!=1:raise ValueError('Upstream probe context changed: '+old)
            script=script.replace(old,new)
        patcher=output/'patch-panic-reset.py';patcher.write_text(script)
    with (output/'instrumentation.log').open('w') as log:
        probes=['--panic-screen','--no-reset'] if options.mode=='console' else ['--reset-delay','6']
        if options.mode=='kprintf-return-reset':probes=['--no-reset']
        if reset_after:
            probes += ['--reset-after',reset_after,'--occurrence','1','--in',reset_function]
        if options.mode in panic_reset_modes:probes += ['--panic-screen']
        subprocess.run([sys.executable,patcher,
                        candidate,*probes],check=True,env=env,stdout=log,stderr=subprocess.STDOUT)
        if options.mode=='console-before-reset':
            skip_checkpoint_callee(candidate,geometry,tools/'llvm-nm',output)
            log.write('Console callee skipped in terminating diagnostic cave: reset BEFORE console after 6 seconds\n');log.flush()
        if options.mode=='kprintf-return-reset':
            patch_kprintf_return(candidate,geometry,tools/'llvm-nm',output,env)
            log.write('Local checked RET checkpoint installed at end of PE_init_kprintf\n');log.flush()
        # Entry/panic instrumentation changes __text. Refresh the source
        # provider's build-time POST HMAC; its runtime checks remain enabled.
        if options.prelinked_crypto:
            if b'_source_corecrypto14_bootstrap\0' in candidate.read_bytes():
                raise ValueError('Prelinked crypto profile still includes source bootstrap')
            log.write('Source-only provider absent by build configuration; original POST unchanged on prelink\n')
        else:
            subprocess.run([sys.executable,ROOT/'sources/UniXNU/scripts/seal-source-crypto-kernel.py',
                            candidate],check=True,env=env,stdout=log,stderr=subprocess.STDOUT)
    inspect(candidate.read_bytes())
    adt=ROOT/'artifacts/xnu-bootstrap/kernel.macho.adt'
    shutil.copyfile(adt,output/'kernel.macho.adt')
    manifest={'kind':'XNU 10063.141.1 source kernel with checked '+('entry/MMU bars and panic screen' if options.mode=='console' else '6-second '+options.mode+' checkpoint'),
              'source_sha256':digest(original),'kernel_sha256':digest(candidate),'adt_sha256':digest(adt),
              'ci_repo':'agcarbajo/UniXNU-q2q','ci_run':options.ci_run,
              'ci_report':report,'loader_span_bytes':geometry['span_bytes'],
              'configuration':('prelinked original crypto' if options.prelinked_crypto else 'source crypto')+' + generic ArmDTPlatform/ArmCpu; one CPU in X910 ADT',
              'native_ufs':False,'native_gpu':False,'apple_userland':False,
              'reset_probe_installed':options.mode!='console','reset_delay_seconds':6 if options.mode!='console' else None,
              'reset_after': reset_after,
              'reset_in': reset_function if reset_after else None,
              'reset_occurrence': 1 if reset_after else None,
              'reset_at_return': '_PE_init_kprintf' if options.mode=='kprintf-return-reset' else None,
              'reset_before': options.mode=='console-before-reset',
              'panic_screen': options.mode=='console' or options.mode in panic_reset_modes,
              'magenta_probe': options.mode not in panic_reset_modes and options.mode!='console','panic_reset_seconds': 30 if options.mode=='console' else None,
              'x910_kernel_entered':False}
    (output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print(json.dumps({k:v for k,v in manifest.items() if k!='ci_report'},indent=2))


if __name__=='__main__':main()
