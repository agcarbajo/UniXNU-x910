"""Re-attribute W-row flips with a shift s (the blank frames before the window): flip(k) = V(k-s) + offer(k-s). The right s gives no
flip before its own validation; prints the corrected validation->flip histogram for burst swaps (interval < 40 ms) inside t0..t1 (uptime s).
usage: offerfix.py <logdir> [t0 t1]"""
import re,sys,collections
from pathlib import Path
d=Path(sys.argv[1]);t0=float(sys.argv[2]) if len(sys.argv)>2 else 0;t1=float(sys.argv[3]) if len(sys.argv)>3 else 1e9
text=(d/'slots.txt').read_text(errors='replace');W={}
for m in re.finditer(r'^W(\d+) t=(\d+)\.(\d+)s \+(\d+)ms offer=(-?\d+)ms',text,re.M):
    W[int(m.group(1))]=(int(m.group(2))*1000+int(m.group(3)),int(m.group(5)))
best=None
for s in range(0,4):
    neg=tot=0
    for k in W:
        if k-s in W and W[k-s][1]>=0:
            tot+=1;flip=W[k-s][0]+W[k-s][1]
            if flip<W[k][0]-1:neg+=1
    print(f'shift {s}: flips before own validation {neg} of {tot}')
    if best is None or neg<best[1]:best=(s,neg)
s=best[0];h=collections.Counter();vals=[]
for k in sorted(W):
    if k-s not in W or k+1 not in W or W[k-s][1]<0:continue
    if not (t0*1000<=W[k][0]<=t1*1000):continue
    if W[k+1][0]-W[k][0]>=40:continue
    o=W[k-s][0]+W[k-s][1]-W[k][0];vals.append(o);h[min(o//2*2,60)]+=1
tot=sum(h.values());print('shift',s,'corrected validation->flip, burst swaps n=',tot)
for b in sorted(h):print(f'  {b:3d}-{b+2:<3d} ms {h[b]:5d} {100*h[b]/tot:5.1f}% '+'#'*int(60*h[b]/tot))
vals.sort();print('median',vals[len(vals)//2],'p90',vals[int(len(vals)*.9)],'mean %.1f'%(sum(vals)/len(vals)))
