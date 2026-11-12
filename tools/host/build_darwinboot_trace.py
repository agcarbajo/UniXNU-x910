"""Diagnostic copy of the qualified restore loader: mark cache and MMU transition."""
from pathlib import Path
import hashlib,json,shutil,subprocess
ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')
out=ROOT/'artifacts/darwinboot-transition-trace';out.mkdir(exist_ok=False)
package=REPO/'DarwinBootTrace'
shutil.copytree(REPO/'DarwinBootOwned/Driver',package/'Driver',dirs_exist_ok=True)
reference=ROOT/'artifacts/darwinboot-owned-restore-select'
assert hashlib.sha256((reference/'DarwinBootOwned.efi').read_bytes()).hexdigest()=='4d95afed8c94d1da23dc29c5fa019f03e3b001654d884edcd9959f039f265220'
c=(reference/'DarwinBoot.c').read_text()
c=c.replace('means the kernel entry code ran.', 'means the loader transition code ran.')
(package/'Driver/DarwinBoot.c').write_text(c)
source=(ROOT/'sources/UniXNU/drivers/DarwinBoot/DarwinBootPkg/Driver/Entry.S').read_text()
entry=source.replace('  msr daifset, #15','  msr daifset, #15\n  mov x12, x4\n  mov x13, x5',1)
def paint(band,color):
    return f'''  // Trace band {band}; caller arguments x0..x3 and scratch x12/x13 preserved.
  cbz x12, trace_{band}_done
  lsr x9, x13, #4
  bic x9, x9, #7
  mov x14, #{band}
  mul x14, x9, x14
  add x11, x12, x14
  mov w10, #{color & 65535}
  movk w10, #{color >> 16}, lsl #16
trace_{band}_loop:
  stp w10, w10, [x11], #8
  subs x9, x9, #8
  b.hi trace_{band}_loop
  dsb sy
trace_{band}_done:
'''
orange=paint(3,0xffff8000);red=paint(4,0xffff0000)
assert entry.count('  mrs x4, sctlr_el1')==1 and entry.count('  br x1')==1
entry=entry.replace('  mrs x4, sctlr_el1',orange+'  mrs x4, sctlr_el1').replace('  br x1',red+'  br x1')
assert entry.replace(orange,'').replace(red,'').replace('  msr daifset, #15\n  mov x12, x4\n  mov x13, x5','  msr daifset, #15')==source
(package/'Driver/Entry.S').write_text(entry)
(out/'Entry.S').write_text(entry)
inf=(package/'Driver/DarwinBoot.inf').read_text().replace('BASE_NAME = DarwinBootOwned','BASE_NAME = DarwinBootTrace').replace('B09F242C-CC9C-43A5-A3D8-D260A289A13D','B09F242C-CC9C-43A5-A3D8-D260A289A13E')
(package/'Driver/DarwinBoot.inf').write_text(inf)
dsc=(REPO/'DarwinBootOwned/DarwinBootOwned.dsc').read_text().replace('DarwinBootOwned','DarwinBootTrace')
(package/'DarwinBootTrace.dsc').write_text(dsc)
build='''set -euo pipefail
repo=/home/agcar/unixnu-gts9u-20261022
cd "$repo"
export WORKSPACE="$repo"
export PACKAGES_PATH="$repo:$repo/Mu_Basecore:$repo/External/UniXNU"
export EDK_TOOLS_PATH="$repo/Mu_Basecore/BaseTools"
export PATH="$repo/.venv/bin:$EDK_TOOLS_PATH/Bin/Mu-Basetools_extdep/Linux-x86:$EDK_TOOLS_PATH/BinWrappers/PosixLike:$PATH"
export CLANGPDB_AARCH64_PREFIX=aarch64-linux-gnu-
export SOURCE_DATE_EPOCH=1792627200
build -p DarwinBootTrace/DarwinBootTrace.dsc -a AARCH64 -t CLANGPDB -b DEBUG -n 4
'''
with (out/'build.log').open('w') as log: subprocess.run(['bash','-c',build],stdout=log,stderr=subprocess.STDOUT,check=True)
driver=out/'DarwinBootTrace.efi'
shutil.copyfile(REPO/'Build/DarwinBootTrace/DEBUG_CLANGPDB/AARCH64/DarwinBootTrace.efi',driver)
shutil.copyfile(package/'Driver/DarwinBoot.c',out/'DarwinBoot.c')
m=dict(driver_sha256=hashlib.sha256(driver.read_bytes()).hexdigest(),reference_loader_sha256=hashlib.sha256((reference/'DarwinBootOwned.efi').read_bytes()).hexdigest(),transition_source_only_additions=True,green='loader entry',orange='after owned-range cache maintenance, before SCTLR transition',red='after MMU/cache disable and TLBI, before kernel BR',physical_tested=False)
(out/'manifest.json').write_text(json.dumps(m,indent=2)+'\n');print(json.dumps(m,indent=2))
