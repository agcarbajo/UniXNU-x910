"""GPU busy ms per flip per 10 s DCVS window: the [gpu dcvs] busy% value changes when a 10 s window completes; flips between two
change points (approximate window) give GPU ms/flip = busy% * 10 s / flips. Also prints the window's level residency.
usage: busyperflip.py <logdir> [t0 t1]"""
import re,sys
from pathlib import Path
d=Path(sys.argv[1]);t0=int(sys.argv[2]) if len(sys.argv)>2 else 0;t1=int(sys.argv[3]) if len(sys.argv)>3 else 10**9
text=(d/'slots.txt').read_text(errors='replace')
rows=[]
for s in re.split(r'^#slot ',text,flags=re.M)[1:]:
    m=re.match(r'(\d+) t=(\d+)s',s)
    g=re.search(r'\[gpu dcvs\] level=\d+ changes=(\d+) failed=\d+ busy=(\d+)% at (220:\d+ 295:\d+ 348:\d+ 401:\d+ 475:\d+ 550:\d+ 615:\d+ 680:\d+)',s)
    f=re.search(r'\[direct scanout\].*?flips (\d+).*?held for the GPU (\d+) total (\d+)us',s)
    if m and g and f: rows.append((int(m.group(2)),int(g.group(2)),g.group(3),int(f.group(1)),int(f.group(2)),int(f.group(3)),g.group(0)))
prev=None
for i,r in enumerate(rows):
    key=(r[1],r[2])
    if prev is None: prev=(i,key);continue
    if key!=prev[1]:
        a=rows[max(0,prev[0])];b=r
        # window = 10 s ending at ~b.t; flips over [b.t-10, b.t]
        start=[x for x in rows if x[0]>=b[0]-10]; s0=start[0]
        df=b[3]-s0[3]; dh=b[4]-s0[4]; dhu=b[5]-s0[5]
        if t0<=b[0]<=t1:
            print(f"window ->{b[0]:4d}s busy {b[1]:3d}%  flips {df:4d} held {dh:4d} wait {dhu/max(dh,1)/1000:5.1f}ms  GPU ms/flip {b[1]*100/max(df,1):6.2f}  [{b[2]}]")
        prev=(i,key)
