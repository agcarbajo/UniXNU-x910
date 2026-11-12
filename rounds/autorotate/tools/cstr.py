import sys,struct,subprocess,re
p=sys.argv[1]; d=open(p,'rb').read()
out=subprocess.run(['otool','-l',p],capture_output=True,text=True).stdout
secs=[(int(m.group(3),16),int(m.group(4),16),int(m.group(5)),m.group(1)) for m in re.finditer(r'sectname (\S+)\n\s+segname (\S+)\n\s+addr (0x[0-9a-f]+)\n\s+size (0x[0-9a-f]+)\n\s+offset (\d+)',out)]
for v in sys.argv[2:]:
    va=int(v,16)
    for a,s,o,n in secs:
        if a<=va<a+s:
            o2=o+va-a; e=d.find(b'\0',o2); print(v,n,d[o2:e].decode('utf-8','replace'))
