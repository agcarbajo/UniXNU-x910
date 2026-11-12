import sys,subprocess,os,re
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)));import dsc
def dis(va,n):
    b=dsc.read(va,n);out=[]
    for i in range(0,len(b),4):
        w=b[i:i+4]
        r=subprocess.run(['wsl','-e','llvm-mc-22','-triple=arm64e-apple-ios','-mattr=+v8.5a,+pauth','-disassemble'],input=' '.join('0x%02x'%c for c in w),capture_output=True,text=True) if False else None
    txt='\n'.join(' '.join('0x%02x'%c for c in b[i:i+4]) for i in range(0,len(b),4))
    r=subprocess.run(['wsl','-e','llvm-mc-22','-triple=arm64e-apple-ios','-mattr=+v8.5a,+pauth','-disassemble'],input=txt,capture_output=True,text=True)
    lines=[l.split(';')[0].strip() for l in r.stdout.splitlines() if l.strip() and not l.strip().startswith(('.',';'))]
    for i,l in enumerate(lines):
        a=va+4*i
        m=re.match(r'(b|bl|b\.\w+|cbz|cbnz|tbz|tbnz)\s+(.*?)#(-?\d+)$',l)
        if m:l+='   -> %x'%(a+int(m.group(3)))
        m=re.match(r'adrp\s+(\w+),\s*#(-?\d+)',l)
        if m:l+='   page %x'%((a&~0xfff)+int(m.group(2)))
        out.append('%x: %s'%(a,l))
    return out
if __name__=='__main__':
    dsc_dir=sys.argv[1];dsc.D=dsc_dir
    print('\n'.join(dis(int(sys.argv[2],16),int(sys.argv[3],0))))
