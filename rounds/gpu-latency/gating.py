"""Is the compositor gated by the previous swap's retirement? With corrected flip times (shift s after the blank frames), the
distribution of V(k+1) - flip(k): a compositor that may queue a second swap validates before the previous flip (negative values); one
that waits for retirement validates after flip + latch (>= ~latch). usage: gating.py <logdir> <shift> <first> t0 t1"""
import re,sys,collections
from pathlib import Path
d=Path(sys.argv[1]);s=int(sys.argv[2]);first=int(sys.argv[3]);t0=float(sys.argv[4])*1000;t1=float(sys.argv[5])*1000
text=(d/'slots.txt').read_text(errors='replace');W={}
for m in re.finditer(r'^W(\d+) t=(\d+)\.(\d+)s \+(\d+)ms offer=(-?\d+)ms',text,re.M):
    W[int(m.group(1))]=(int(m.group(2))*1000+int(m.group(3)),int(m.group(5)))
flip={k:W[k-s][0]+W[k-s][1] for k in W if k>=first+s and k-s in W and W[k-s][1]>=0}
h=collections.Counter();vals=[]
for k in sorted(flip):
    if k+1 not in W or not (t0<=W[k][0]<=t1):continue
    iv=W[k+1][0]-W[k][0]
    if iv>=40:continue
    x=W[k+1][0]-flip[k];vals.append((x,iv,flip[k]-W[k][0]));h[max(-20,min(x//2*2,30))]+=1
tot=sum(h.values());print(d.parent.name,'V(k+1)-flip(k), burst swaps n=',tot)
for b in sorted(h):print(f'  {b:4d}..{b+2:<4d} ms {h[b]:5d} {100*h[b]/tot:5.1f}% '+'#'*int(60*h[b]/tot))
neg=sum(1 for v in vals if v[0]<0);print(f'next validated before this flip: {neg} ({100*neg/max(1,tot):.0f}%)')
# relation interval vs this frame's V->flip
import statistics
for lo,hi in ((0,4),(4,8),(8,12),(12,20),(20,40)):
    sel=[v[1] for v in vals if lo<=v[2]<hi]
    if sel:print(f'  V->flip {lo:2d}-{hi:<2d} ms: n={len(sel):4d} next interval median {statistics.median(sel):5.1f} ms')
