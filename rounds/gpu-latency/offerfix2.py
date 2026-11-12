"""Corrected validation->flip for the W rows: after the round's blank frames every flip is credited `s` swaps too early
(LegacyDisplayProbe.cpp native_legacy_swap_stage: the blank frame's stage 2 marks the oldest swap without done, the blank swap keeps
offered=0 and absorbs the next flip). flip(k) = V(k-s) + offer(k-s) for k past the blank frames. Burst swaps only (next interval < 40 ms).
usage: offerfix2.py <logdir> <shift> <first swap after the blanks> [t0 t1 uptime s]"""
import re,sys,collections
from pathlib import Path
d=Path(sys.argv[1]);s=int(sys.argv[2]);first=int(sys.argv[3]);t0=float(sys.argv[4]) if len(sys.argv)>4 else 0;t1=float(sys.argv[5]) if len(sys.argv)>5 else 1e9
text=(d/'slots.txt').read_text(errors='replace');W={}
for m in re.finditer(r'^W(\d+) t=(\d+)\.(\d+)s \+(\d+)ms offer=(-?\d+)ms',text,re.M):
    W[int(m.group(1))]=(int(m.group(2))*1000+int(m.group(3)),int(m.group(5)))
h=collections.Counter();vals=[];raw=[]
for k in sorted(W):
    if k<first+s or k-s not in W or k+1 not in W or W[k-s][1]<0:continue
    if not (t0*1000<=W[k][0]<=t1*1000) or W[k+1][0]-W[k][0]>=40:continue
    o=W[k-s][0]+W[k-s][1]-W[k][0];vals.append(o);raw.append(W[k][1]);h[min(o//2*2,60)]+=1
tot=sum(h.values());print(d.parent.name,'shift',s,'corrected validation->flip, burst swaps n=',tot)
for b in sorted(h):print(f'  {b:3d}-{b+2:<3d} ms {h[b]:5d} {100*h[b]/tot:5.1f}% '+'#'*int(60*h[b]/tot))
vals.sort();raw.sort()
print('corrected median',vals[len(vals)//2],'p90',vals[int(len(vals)*.9)],'mean %.1f'%(sum(vals)/len(vals)),'| as logged median',raw[len(raw)//2],'p90',raw[int(len(raw)*.9)])
