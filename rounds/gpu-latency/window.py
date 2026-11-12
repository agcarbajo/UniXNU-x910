"""Aggregate counters between two slot times: flips, held share, mean held wait, latch mean, refused in flight, kicks, dcvs changes.
usage: window.py <logdir> t0 t1"""
import re,sys
from pathlib import Path
d=Path(sys.argv[1]);t0=int(sys.argv[2]);t1=int(sys.argv[3])
text=(d/'slots.txt').read_text(errors='replace')
def grab(s):
    r={}
    m=re.match(r'(\d+) t=(\d+)s',s); r['t']=int(m.group(2)) if m else -1
    ds=re.search(r'flips (\d+) mapped \d+ mapfail \d+ latch>50ms (\d+) max (\d+)us mean (\d+)us.*?held for the GPU (\d+) total (\d+)us longest (\d+)us',s)
    if ds: f,_,_,lm,h,ht,_=map(int,ds.groups()); r.update(flips=f,latch=lm*f,held=h,heldus=ht)
    ss=re.search(r'validated (\d+) kicks (\d+) refused\(in flight (\d+) not ready \d+ no head (\d+) latch (\d+)\) fence waits (\d+)',s)
    if ss: v=list(map(int,ss.groups())); r.update(val=v[0],kicks=v[1],infl=v[2],nohead=v[3],latchref=v[4])
    g=re.search(r'\[gpu dcvs\] level=\d+ changes=(\d+).*?wake=(\d+)',s)
    if g: r.update(chg=int(g.group(1)),wake=int(g.group(2)))
    return r
rows=[grab(s) for s in re.split(r'^#slot ',text,flags=re.M)[1:]]
rows=[r for r in rows if 'flips' in r]
a=min((r for r in rows if r['t']>=t0),key=lambda r:r['t']); b=max((r for r in rows if r['t']<=t1),key=lambda r:r['t'])
D={k:b.get(k,0)-a.get(k,0) for k in b}
print(f"{d.parent.name} {a['t']}..{b['t']}s flips {D['flips']} validated {D['val']} held {D['held']} ({100*D['held']/max(1,D['flips']):.0f}%) mean wait {D['heldus']/max(1,D['held'])/1000:.2f} ms  wait/flip {D['heldus']/max(1,D['flips'])/1000:.2f} ms  latch {D['latch']/max(1,D['flips'])/1000:.2f} ms  refused-in-flight/flip {D['infl']/max(1,D['flips']):.2f} nohead {D['nohead']} kicks/flip {D['kicks']/max(1,D['flips']):.1f} dcvs chg {D.get('chg',0)} wake {D.get('wake',0)}")
