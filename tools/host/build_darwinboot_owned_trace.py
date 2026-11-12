"""Run a position independent handoff blob in protected loader-owned RAM."""
from pathlib import Path
import hashlib,json,shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
out=ROOT/'artifacts/darwinboot-owned-trace';out.mkdir(exist_ok=True)
package=REPO/'DarwinBootOwnedTrace'
shutil.copytree(REPO/'DarwinBootOwned/Driver',package/'Driver',dirs_exist_ok=True)
base=ROOT/'artifacts/darwinboot-transition-pre-tlbi'
source=(base/'Entry.S').read_text().split('ASM_FUNC(DarwinEnter)\n',1)[1]
source='.section .text.entry,"ax"\n.global _start\n_start:\n'+source
anchor='  mov x13, x5\n'
source=source.replace(anchor,anchor+'''  adr x19, trace_state
  stp x0, x4, [x19]
  stp x5, xzr, [x19, #16]
  adr x9, trace_vectors
  msr vbar_el1, x9
  isb
''',1)
def phase(n):return f'  mov x20, #{n}\n  str x20, [x19, #24]\n'
source=source.replace('  add x5, x2, x3',phase(1)+'  add x5, x2, x3')
source=source.replace('trace_3_done:\n','trace_3_done:\n'+phase(2))
source=source.replace('trace_6_done:\n','trace_6_done:\n'+phase(3))
source=source.replace('  msr sctlr_el1, x4',phase(4)+'  dc cvac, x19\n  dsb sy\n  msr sctlr_el1, x4')
source=source.replace('  msr sctlr_el1, x4\n  isb','  msr sctlr_el1, x4\n  isb\n'+phase(5))
source=source.replace('  br x1',phase(6)+'  br x1')
source+='''
.balign 2048
.global trace_vectors
trace_vectors:
.rept 16
 b trace_exception
 .balign 128
.endr
trace_exception:
 adr x0, trace_state
 mrs x1, esr_el1
 mrs x2, elr_el1
 mrs x3, far_el1
 mrs x4, spsr_el1
 mrs x5, sctlr_el1
 stp x1, x2, [x0, #32]
 stp x3, x4, [x0, #48]
 str x5, [x0, #64]
 adrp x9, trace_stack_top
 add x9, x9, :lo12:trace_stack_top
 mov sp, x9
 bl trace_fault_display
.global trace_fault_park
trace_fault_park:
 wfe
 b trace_fault_park
.balign 16
.global trace_state
trace_state:
 .zero 80
'''
helpers='''#include <AsmMacroLib.h>
ASM_FUNC(DarwinCurrentEl)
 mrs x0, CurrentEL
 ret
// x0=destination, x1=bytes. Explicitly synchronize copied executable bytes.
ASM_FUNC(DarwinSyncCode)
 add x1, x0, x1
 mrs x2, ctr_el0
 ubfx x3, x2, #16, #4
 mov x4, #4
 lsl x3, x4, x3
 sub x5, x3, #1
 bic x5, x0, x5
1:
 dc civac, x5
 add x5, x5, x3
 cmp x5, x1
 b.lo 1b
 dsb sy
 and x2, x2, #15
 lsl x3, x4, x2
 sub x5, x3, #1
 bic x5, x0, x5
2:
 ic ivau, x5
 add x5, x5, x3
 cmp x5, x1
 b.lo 2b
 dsb sy
 isb
 ret
'''
(package/'Driver/Entry.S').write_text(helpers)
shared=ROOT/'sources/UniXNU/drivers/DarwinBoot/DarwinBootPkg/Driver'
flags=['--target=aarch64-none-elf','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-mgeneral-regs-only','-fpie','-Wall','-Wextra','-Werror','-I'+str(ROOT/'firmware/HandoffProbe'),'-I'+str(shared)]
subprocess.run(['clang-22',*flags,'-c',ROOT/'firmware/HandoffTrace/Fault.c','-o',out/'fault.o'],check=True)
relocations=subprocess.check_output(['llvm-readelf-22','-r',out/'fault.o'],text=True)
assert not any(bad in relocations for bad in ('R_AARCH64_ABS64','R_AARCH64_ABS32','R_AARCH64_MOVW_UABS','R_AARCH64_ADR_GOT'))
c=(base/'DarwinBoot.c').read_text()
c=c.replace('VOID EFIAPI DarwinEnter (UINT64 Args, UINT64 Entry, UINT64 Memory, UINT64 Size, UINT64 VideoBase, UINT64 VideoBytes);','''VOID EFIAPI DarwinSyncCode (UINT64 Address, UINT64 Bytes);
typedef VOID (EFIAPI *DARWIN_HANDOFF)(UINT64,UINT64,UINT64,UINT64,UINT64,UINT64);
#include "HandoffBlob.h"''')
assert '#include "HandoffBlob.h"' in c
c=c.replace('  UINT64                          WindowSize;', '  UINT64                          WindowSize;\n  UINT64                          TrampolineAddress;')
anchor='  Used = ALIGN_VALUE (AddonAddress + AddonSize, SIZE_16KB) - Address;'
assert c.count(anchor)==1
c=c.replace(anchor,'''  TrampolineAddress = ALIGN_VALUE (AddonAddress + AddonSize, SIZE_16KB);
  Used = ALIGN_VALUE (TrampolineAddress + HANDOFF_IMAGE_BYTES, SIZE_16KB) - Address;''')
anchor='  FreePool (Image); Image = NULL;'
assert c.count(anchor)==1
c=c.replace(anchor,'''  CopyMem ((VOID *)(UINTN)TrampolineAddress, mHandoffBlob, sizeof (mHandoffBlob));
  DarwinSyncCode (TrampolineAddress, sizeof (mHandoffBlob));
  Print (L"X910 OWNED HANDOFF: pa=0x%lx bytes=0x%lx\\n", TrampolineAddress, (UINT64)HANDOFF_IMAGE_BYTES);
'''+anchor)
anchor='      DarwinEnter (ArgsAddress, Address + Kernel.Entry - Kernel.Base, Address, WindowSize, Video[0], Video[2] * Video[4]);'
assert c.count(anchor)==1
c=c.replace(anchor,'      ((DARWIN_HANDOFF)(UINTN)TrampolineAddress) (ArgsAddress, Address + Kernel.Entry - Kernel.Base, Address, WindowSize, Video[0], Video[2] * Video[4]);')
(out/'DarwinBoot.c').write_text(c);(package/'Driver/DarwinBoot.c').write_text(c)
inf=(package/'Driver/DarwinBoot.inf').read_text().replace('BASE_NAME = DarwinBootOwned','BASE_NAME = DarwinBootOwnedTrace').replace('B09F242C-CC9C-43A5-A3D8-D260A289A13D','B09F242C-CC9C-43A5-A3D8-D260A289A141')
(package/'Driver/DarwinBoot.inf').write_text(inf)
dsc=(REPO/'DarwinBootOwned/DarwinBootOwned.dsc').read_text().replace('DarwinBootOwned','DarwinBootOwnedTrace')
(package/'DarwinBootOwnedTrace.dsc').write_text(dsc)
build='''set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootOwnedTrace/DarwinBootOwnedTrace.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4
'''
reports={}
for negative in (False,True):
    kind='negative-udf' if negative else 'normal'
    stage=out/kind;stage.mkdir(exist_ok=True)
    asm=source
    if negative:
        assert asm.count(phase(5))==1
        asm=asm.replace(phase(5),phase(5)+'  udf #0\n')
    (stage/'blob.S').write_text(asm)
    subprocess.run(['clang-22',*flags,'-c',stage/'blob.S','-o',stage/'blob.o'],check=True)
    subprocess.run(['ld.lld-22','-T',ROOT/'firmware/HandoffTrace/link.ld',stage/'blob.o',out/'fault.o','-o',stage/'blob.elf'],check=True)
    reloc=subprocess.check_output(['llvm-readelf-22','-r',stage/'blob.elf'],text=True)
    assert 'There are no relocations' in reloc
    subprocess.run(['llvm-objcopy-22','-O','binary',stage/'blob.elf',stage/'blob.bin'],check=True)
    syms={r[2]:int(r[0],16) for l in subprocess.check_output(['llvm-nm-22',stage/'blob.elf'],text=True).splitlines() if len(r:=l.split())==3}
    assert syms['_start']==0 and syms['trace_vectors']%2048==0 and syms['__image_end']<=65536
    blob=(stage/'blob.bin').read_bytes();assert len(blob)<=syms['__image_end']
    header='#define HANDOFF_IMAGE_BYTES '+str(syms['__image_end'])+'\nSTATIC CONST UINT8 mHandoffBlob[] = {\n'+','.join(str(v) for v in blob)+'\n};\n'
    (package/'Driver/HandoffBlob.h').write_text(header)
    with (stage/'build.log').open('w') as log:subprocess.run(['bash','-c',build],stdout=log,stderr=subprocess.STDOUT,check=True)
    driver=stage/'DarwinBootOwnedTrace.efi';shutil.copyfile(REPO/'Build/DarwinBootOwnedTrace/DEBUG_CLANGPDB/AARCH64/DarwinBootOwnedTrace.efi',driver)
    reports[kind]=dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),blob_sha256=hashlib.sha256(blob).hexdigest(),file_bytes=len(blob),image_bytes=syms['__image_end'],symbols=syms,injected_fault=negative)
    reports[kind].update(reference_loader_sha256='4d95afed8c94d1da23dc29c5fa019f03e3b001654d884edcd9959f039f265220',owned_trampoline=True,exception_vectors=True,sync_copy_before_execution=True,top_of_kernel_data_includes_blob=True)
    (stage/'manifest.json').write_text(json.dumps(reports[kind],indent=2)+'\n')
(out/'manifest.json').write_text(json.dumps(reports,indent=2)+'\n');print(json.dumps(reports,indent=2))
