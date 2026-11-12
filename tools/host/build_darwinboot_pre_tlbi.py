"""Diagnostic copy of the qualified restore loader: mark cache and MMU transition."""
from pathlib import Path
import hashlib,json,shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
out=ROOT/'artifacts/darwinboot-transition-pre-tlbi';out.mkdir(exist_ok=False)
package=REPO/'DarwinBootPreTlbi'
shutil.copytree(REPO/'DarwinBootOwned/Driver',package/'Driver',dirs_exist_ok=True)
reference=ROOT/'artifacts/darwinboot-owned-restore-select'
assert hashlib.sha256((reference/'DarwinBootOwned.efi').read_bytes()).hexdigest()=='4d95afed8c94d1da23dc29c5fa019f03e3b001654d884edcd9959f039f265220'
c=(reference/'DarwinBoot.c').read_text()
c=c.replace('means the kernel entry code ran.', 'means the loader transition code ran.')
c=c.replace('Exiting boot services. A green bar across the top', 'Preparing XNU: cyan bar shows cache progress. Please wait.\\nA green bar across the top')
(package/'Driver/DarwinBoot.c').write_text(c)
source=(ROOT/'sources/UniXNU/drivers/DarwinBoot/DarwinBootPkg/Driver/Entry.S').read_text()
entry=source.replace('  msr daifset, #15','  msr daifset, #15\n  mov x12, x4\n  mov x13, x5',1)
def paint(band,color):
    return f'''  // Bounded 128x16 marker, not a full framebuffer band.
  cbz x12, trace_{band}_done
  lsr x9, x13, #4
  bic x9, x9, #7
  mov x14, #{band}
  mul x14, x9, x14
  add x9, x12, x14
  ldr x17, [x0, #0x38]
  sub x17, x17, #512
  mov w10, #{color & 65535}
  movk w10, #{color >> 16}, lsl #16
  mov x14, #16
trace_{band}_row:
  mov x11, #64
trace_{band}_loop:
  stp w10, w10, [x9], #8
  subs x11, x11, #1
  b.hi trace_{band}_loop
  add x9, x9, x17
  subs x14, x14, #1
  b.hi trace_{band}_row
  dsb sy
trace_{band}_done:
'''
setup='''  // Thirty-two real completed chunks of the owned cache-maintenance range.
  lsr x16, x3, #5
  add x15, x4, x16
  ldr x8, [x0, #0x38]
  lsr x8, x8, #5
  bic x8, x8, #7
  mov x9, x12
  mov w7, #0xffff
  movk w7, #0xff00, lsl #16
  ldr x14, [x0, #0x38]
  sub x14, x14, x8
'''
progress='''  cmp x4, x15
  b.lo progress_skip
  cbz x12, progress_next
  cbz x8, progress_next
  mov x17, x9
  mov x10, #16
progress_row:
  mov x11, x8
progress_pixel:
  stp w7, w7, [x17], #8
  subs x11, x11, #8
  b.hi progress_pixel
  add x17, x17, x14
  subs x10, x10, #1
  b.hi progress_row
  add x9, x9, x8
  dsb sy
progress_next:
  add x15, x15, x16
progress_skip:
'''
anchor='  bic x4, x2, x7\n  dsb sy\n1:'
assert entry.count(anchor)==1
entry=entry.replace(anchor,'  bic x4, x2, x7\n'+setup+'  dsb sy\n1:')
anchor='  cmp x4, x5\n  b.lo 1b'
assert entry.count(anchor)==1
entry=entry.replace(anchor,progress+anchor)
orange=paint(3,0xffff8000);pink=paint(4,0xffff00ff);red=paint(5,0xffff0000)
entry=entry.replace('  mrs x4, sctlr_el1',orange+'  mrs x4, sctlr_el1').replace('  isb\n  tlbi vmalle1','  isb\n'+pink+'  tlbi vmalle1').replace('  br x1',red+'  br x1')
assert entry.replace(orange,'').replace(pink,'').replace(red,'').replace(setup,'').replace(progress,'').replace('  msr daifset, #15\n  mov x12, x4\n  mov x13, x5','  msr daifset, #15')==source
# Relocate the unchanged TLBI+barrier sequence as one unit, with UEFI MMU on.
sequence='  tlbi vmalle1\n  dsb sy\n  isb\n'
assert entry.count(sequence)==1
entry=entry.replace(sequence,'')
white=paint(6,0xffffffff)
anchor='trace_3_done:\n  mrs x4, sctlr_el1'
assert entry.count(anchor)==1
entry=entry.replace(anchor,'trace_3_done:\n'+sequence+white+'  mrs x4, sctlr_el1')
assert entry.count('  tlbi vmalle1')==1
(package/'Driver/Entry.S').write_text(entry)
(out/'Entry.S').write_text(entry)
inf=(package/'Driver/DarwinBoot.inf').read_text().replace('BASE_NAME = DarwinBootOwned','BASE_NAME = DarwinBootPreTlbi').replace('B09F242C-CC9C-43A5-A3D8-D260A289A13D','B09F242C-CC9C-43A5-A3D8-D260A289A140')
(package/'Driver/DarwinBoot.inf').write_text(inf)
dsc=(REPO/'DarwinBootOwned/DarwinBootOwned.dsc').read_text().replace('DarwinBootOwned','DarwinBootPreTlbi')
(package/'DarwinBootPreTlbi.dsc').write_text(dsc)
build='''set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootPreTlbi/DarwinBootPreTlbi.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4
'''
with (out/'build.log').open('w') as log: subprocess.run(['bash','-c',build],stdout=log,stderr=subprocess.STDOUT,check=True)
driver=out/'DarwinBootPreTlbi.efi'
shutil.copyfile(REPO/'Build/DarwinBootPreTlbi/DEBUG_CLANGPDB/AARCH64/DarwinBootPreTlbi.efi',driver)
shutil.copyfile(package/'Driver/DarwinBoot.c',out/'DarwinBoot.c')
m=dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),reference_loader_sha256=hashlib.sha256((reference/'DarwinBootOwned.efi').read_bytes()).hexdigest(),transition_source_only_additions=False,tlbi_before_mmu_disable=True,tlbi_removed=False,white='TLBI and barriers completed with firmware MMU on',green='loader entry',orange='after owned-range cache maintenance, before SCTLR transition',pink='after SCTLR write and ISB',red='before kernel BR; TLBI already completed before MMU disable',cache_progress_chunks=32,marker_width=128,marker_height=16,physical_tested=False)
(out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(m,indent=2))
