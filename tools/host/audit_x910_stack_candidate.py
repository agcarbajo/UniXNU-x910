"""Verify thread stack allocation constant and exception guard agree at 64 KiB."""
from pathlib import Path
import hashlib,json,struct,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho,backed_offset
folder=Path(sys.argv[1]);kernel=folder/'kernel.macho';blob=kernel.read_bytes();image=macho(blob)
names={p[2]:int(p[0],16) for line in subprocess.check_output(['llvm-nm-22','--defined-only',kernel],text=True).splitlines() if len(p:=line.split())==3}
def read(va,n):
    at=backed_offset(image['segments'],va,n,len(blob));return blob[at:at+n]
# This SECURITY_READ_ONLY_LATE global is zero in the file and initialized by
# stack_init at boot. Qualify its actual MOVZ/ADRP/STR assignment, then verify
# the live value independently in QEMU.
initial=struct.unpack('<Q',read(names['_kernel_stack_size'],8))[0]
assert initial==0,('Unexpected pre-startup stack value',initial)
start=names['_stack_init'];init=struct.unpack('<32I',read(start,128));assignments=0
for i,w in enumerate(init[:-4]):
    if w!=0x52a00029:continue  # MOVZ W9,#1,LSL#16 = 65536
    adrp,store=init[i+3:i+5]
    assert adrp&0x9f00001f==0x90000014 and store&0xffc003ff==0xf9000289
    immediate=((adrp>>5)&0x7ffff)*4+((adrp>>29)&3)
    if immediate&(1<<20):immediate-=1<<21
    page=((start+(i+3)*4)&~4095)+(immediate<<12)
    assert page+((store>>10)&4095)*8==names['_kernel_stack_size']
    assignments+=1
assert assignments==1,'Missing unique 64 KiB stack_init assignment'
size=65536
words=struct.unpack('<32I',read(names['el1_sp0_synchronous_vector_long'],128))
# SUB x3,x2,#16,LSL#12 for the thread stack; the separate interrupt-stack guard
# remains SUB x3,x2,#4,LSL#12. Preserve both guard checks and their branches.
assert 0xd1404043 in words and 0xd1401043 in words,'Thread/interrupt exception bounds mismatch'
assert '_x910_stack_overflow_report' in names,'Overflow trace missing'
result=dict(passed=True,kernel_sha256=hashlib.sha256(blob).hexdigest(),thread_stack_bytes=size,
            interrupt_stack_bytes=16384,exception_thread_stack_guard_bytes=65536,hardware_tested=False)
(folder/'stack-size-recheck.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS: 64 KiB allocation constant and thread exception guard agree; 16 KiB interrupt guard retained')
