"""Long validation->flip delays in the W rows: for each swap with offer > LIMIT ms, when it flipped relative to the next swap's
validation (a flip within a few ms after the next validation = the swap sat until the next kick) and to the previous flip.
usage: longoffers.py <logdir> [limit_ms]"""
import re,sys,collections
from pathlib import Path
d=Path(sys.argv[1]);lim=int(sys.argv[2]) if len(sys.argv)>2 else 60
text=(d/'slots.txt').read_text(errors='replace')
W={}
for m in re.finditer(r'^W(\d+) t=(\d+)\.(\d+)s \+(\d+)ms offer=(-?\d+)ms',text,re.M):
    W[int(m.group(1))]=(int(m.group(2))*1000+int(m.group(3)),int(m.group(5)))
ns=sorted(W);hist=collections.Counter();n=0;rows=[]
for a in ns:
    v,o=W[a]
    if o<lim or a+1 not in W or a-1 not in W:continue
    f=v+o;vn=W[a+1][0];pv,po=W[a-1];pf=pv+po
    n+=1;k=f-vn;hist['flip-nextval in [0,15]ms' if 0<=k<=15 else 'flip-nextval <0 (flipped before next validation)' if k<0 else 'flip-nextval >15ms']+=1
    rows.append(f'W{a} val {v/1000:.3f} offer {o} ms  prev flip {pf/1000:.3f} (+{v-pf} ms rel. this val)  next val {vn/1000:.3f}  flip-nextval {k:+d} ms')
print(d.parent.name,'swaps with offer >=',lim,'ms:',n,dict(hist))
for r in rows[:40]:print(' ',r)
