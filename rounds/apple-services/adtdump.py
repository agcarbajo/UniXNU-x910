import struct,sys
d=open(sys.argv[1],'rb').read(); want=sys.argv[2:]
def node(o,path):
    np,nc=struct.unpack_from('<II',d,o);o+=8;props={}
    for i in range(np):
        n=d[o:o+32].split(b'\0')[0].decode('latin1');l,=struct.unpack_from('<I',d,o+32);l&=0x7fffffff
        props[n]=d[o+36:o+36+l];o+=36+((l+3)&~3)
    name=props.get('name',b'').rstrip(b'\0').decode('latin1');p=path+'/'+name if path else name
    for k,v in props.items():
        if any(w in k for w in want): print(p,k,v.hex() if len(v)<=64 else v[:64].hex()+'...', repr(v[:40]))
    for i in range(nc): o=node(o,p)
    return o
node(0,'')
