"""Across rounds: per completed 10 s DCVS window with >=50 flips, GPU busy ms per flip vs held share and held wait per flip.
Busy windows are matched to the flips of the 10 s that end at the first slot showing the new value (+-2 s alignment error).
usage: busycorr.py <logdir>..."""
import re,sys
from pathlib import Path
pts=[]
for arg in sys.argv[1:]:
    d=Path(arg);text=(d/'slots.txt').read_text(errors='replace');rows=[]
    for s in re.split(r'^#slot ',text,flags=re.M)[1:]:
        m=re.match(r'(\d+) t=(\d+)s',s)
        g=re.search(r'\[gpu dcvs\] level=\d+ changes=\d+ failed=\d+ busy=(\d+)% at (\S+ \S+ \S+ \S+ \S+ \S+ \S+ \S+)',s)
        f=re.search(r'\[direct scanout\].*?flips (\d+).*?mean (\d+)us.*?held for the GPU (\d+) total (\d+)us',s)
        if m and g and f:rows.append((int(m.group(2)),int(g.group(1)),g.group(2),int(f.group(1)),int(f.group(2))*int(f.group(1)),int(f.group(3)),int(f.group(4))))
    for i in range(1,len(rows)):
        if (rows[i][1],rows[i][2])==(rows[i-1][1],rows[i-1][2]):continue
        b=rows[i];s0=[x for x in rows if x[0]>=b[0]-10][0]
        df=b[3]-s0[3]
        if df<50:continue
        pts.append((d.parent.name,b[0],b[1]*100/df,(b[5]-s0[5])/df,(b[6]-s0[6])/df/1000,(b[4]-s0[4])/df/1000,df/10))
pts.sort(key=lambda p:p[2])
print('round   t   gpu_ms/flip held_share wait_ms/flip latch_ms fps')
for p in pts:print(f'{p[0]:8s}{p[1]:4d} {p[2]:8.2f} {p[3]:9.2f} {p[4]:9.2f} {p[5]:8.2f} {p[6]:5.1f}')
import statistics as st
xs=[p[2] for p in pts];ys=[p[4] for p in pts];hs=[p[3] for p in pts]
if len(xs)>2:
    print('n',len(xs),'corr(gpu_ms/flip, wait/flip)=%.2f'%st.correlation(xs,ys),'corr(gpu_ms/flip, held share)=%.2f'%st.correlation(xs,hs))
    sl,ic=st.linear_regression(xs,ys);print('wait/flip = %.2f * gpu_ms/flip + %.2f'%(sl,ic))
