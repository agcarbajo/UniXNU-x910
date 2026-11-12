"""Check source-kernel identity and the v26 DarwinBoot Mach-O geometry contract."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess


def inspect(data):
    if len(data)<32 or struct.unpack_from('<4I',data)!=(0xfeedfacf,0x100000c,0,2):
        raise ValueError('Expected non-arm64e ARM64 MH_EXECUTE')
    count,command_bytes=struct.unpack_from('<II',data,16)
    if not 0<count<=256 or command_bytes>len(data)-32:
        raise ValueError('Invalid Mach-O load command bounds')
    end=32+command_bytes;offset=32;entry=None;segments=[]
    for _ in range(count):
        if offset+8>end:raise ValueError('Truncated load command')
        cmd,size=struct.unpack_from('<II',data,offset)
        if size<8 or size%8 or offset+size>end:raise ValueError('Invalid load command length')
        if cmd==0x19:
            if size<72:raise ValueError('Truncated segment')
            name,base,length,fileoff,filebytes,maxprot,prot,sections,flags=struct.unpack_from('<16sQQQQiiII',data,offset+8)
            if sections>(size-72)//80:raise ValueError('Truncated section table')
            if length:
                if len(segments)>=64 or length>0x10000000 or base+length>=1<<64 or filebytes>length or fileoff+filebytes>len(data):
                    raise ValueError('Segment exceeds v26 limits')
                item=dict(name=name.rstrip(b'\0').decode('ascii'),base=base,bytes=length,
                          file_offset=fileoff,file_bytes=filebytes,protection=prot)
                if any(base<other['base']+other['bytes'] and other['base']<base+length for other in segments):
                    raise ValueError('Overlapping segments')
                segments.append(item)
        if cmd==5:
            if entry is not None or size!=288 or struct.unpack_from('<II',data,offset+8)!=(6,68):
                raise ValueError('Invalid ARM64 LC_UNIXTHREAD')
            entry=struct.unpack_from('<Q',data,offset+272)[0]
        offset+=size
    if offset!=end or entry is None or not segments:raise ValueError('Incomplete Mach-O')
    base=min(s['base'] for s in segments);top=max(s['base']+s['bytes'] for s in segments)
    if base%4096 or entry%4 or top-base>0x10000000-0x200000:
        raise ValueError('Image span/alignment exceeds v26 parser limits')
    if not any(s['base']<=entry<s['base']+s['file_bytes'] and s['protection']&4 for s in segments):
        raise ValueError('Entry not file-backed executable code')
    return dict(sha256=hashlib.sha256(data).hexdigest(),file_bytes=len(data),
                entry_va=hex(entry),base_va=hex(base),end_va=hex(top),span_bytes=top-base,
                segments=segments,loader_geometry_passed=True,xnu_hardware_tested=False)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kernel',type=Path)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--llvm-nm',default='llvm-nm-22')
    options=parser.parse_args()
    data=options.kernel.read_bytes();result=inspect(data)
    names=set()
    for line in subprocess.check_output([options.llvm_nm,'--defined-only',str(options.kernel)],text=True).splitlines():
        parts=line.split()
        if len(parts)==3:names.add(parts[2])
    # Mach-O uses LC_UNIXTHREAD; its entry does not have to export `_start`.
    required=['_start_first_cpu','_arm_init','_panic','_vinfo',
              '_armdt_platform_configured','_armcpu_registered','_armcpu_timer_interrupts']
    result['required_symbols']={s:s in names for s in required}
    if not all(result['required_symbols'].values()):raise ValueError('Missing source-kernel/platform symbols')
    if b'Darwin Kernel Version 23.6.0' not in data:
        raise ValueError('Unexpected Darwin kernel version')
    result['darwin_version']='23.6.0'
    result['entry_source']='LC_UNIXTHREAD (file-backed executable address validated)'
    options.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='segments'},indent=2))


if __name__=='__main__':main()
