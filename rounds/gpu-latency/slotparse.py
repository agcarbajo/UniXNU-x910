"""Parse decoded round slots.txt into per-slot counters; print deltas between slots in a window.
usage: slotparse.py <logdir> t0 t1 [step]"""
import re,sys
from pathlib import Path
d=Path(sys.argv[1]);t0=int(sys.argv[2]);t1=int(sys.argv[3])
text=(d/'slots.txt').read_text(errors='replace')
rows=[]
for s in re.split(r'^#slot ',text,flags=re.M)[1:]:
    m=re.match(r'(\d+) t=(\d+)s',s)
    if not m: continue
    r={'t':int(m.group(2))}
    ds=re.search(r'flips (\d+) mapped \d+ mapfail \d+ latch>50ms (\d+) max (\d+)us mean (\d+)us.*?held for the GPU (\d+) total (\d+)us longest (\d+)us',s)
    if ds:
        f,l50,lmax,lmean,h,ht,hl=map(int,ds.groups()); r.update(flips=f,latchsum=lmean*f,held=h,heldus=ht)
    ss=re.search(r'\[swap stats\] validated (\d+) kicks (\d+) refused\(in flight (\d+) not ready (\d+) no head (\d+) latch (\d+)\) fence waits (\d+) .*?latches (\d+) retires (\d+) slow (\d+) longest (\d+)us max depth (\d+) \| rings tl=(\d+) stall=(\d+) dcvs=(\d+)',s)
    if ss:
        v=list(map(int,ss.groups()));r.update(val=v[0],kicks=v[1],infl=v[2],nohead=v[4],fw=v[6],lat=v[7],ret=v[8],depth=v[11],dcvslog=v[14])
    g=re.search(r'\[gpu dcvs\] level=(\d+) changes=(\d+) failed=(\d+) busy=(\d+)% at 220:(\d+) 295:(\d+) 348:(\d+) 401:(\d+) 475:(\d+) 550:(\d+) 615:(\d+) 680:(\d+) boosts touch=(\d+) wake=(\d+)',s)
    if g:
        v=list(map(int,g.groups()));r.update(lvl=v[0],chg=v[1],busy=v[3],dist=v[4:12],wake=v[13])
    c=re.search(r'\[cpu gov\] d0 changes=\d+ mhz=(\d+) busy=(\d+)% \| d1 changes=\d+ mhz=(\d+) busy=(\d+)% \| d2 changes=\d+ mhz=(\d+) busy=(\d+)%',s)
    if c: r['cpu']=tuple(map(int,c.groups()))
    rows.append(r)
def g(r,k): return r.get(k,0)
print(' t   dt flips val  fps held%% wait_ms latch_ms infl/flip nohead kicks/flip dcvsChg/s wake+ busy%% lvl cpu(d0,d1,d2 busy)')
for a,b in zip(rows,rows[1:]):
    if not (t0<=a['t']<=t1): continue
    dt=b['t']-a['t']
    if dt<=0: continue
    df=g(b,'flips')-g(a,'flips'); dh=g(b,'held')-g(a,'held'); dhu=g(b,'heldus')-g(a,'heldus'); dl=g(b,'latchsum')-g(a,'latchsum')
    dv=g(b,'val')-g(a,'val'); di=g(b,'infl')-g(a,'infl'); dn=g(b,'nohead')-g(a,'nohead'); dk=g(b,'kicks')-g(a,'kicks')
    dc=g(b,'chg')-g(a,'chg'); dw=g(b,'wake')-g(a,'wake')
    cpu=b.get('cpu',(0,)*6)
    print(f"{a['t']:4d} {dt:2d} {df:5d} {dv:4d} {df/dt:5.1f} {100*dh/df if df else 0:5.0f} {dhu/dh/1000 if dh else 0:7.2f} {dl/df/1000 if df else 0:7.2f} {di/df if df else 0:6.2f} {dn:5d} {dk/df if df else 0:6.1f} {dc/dt:6.1f} {dw:4d} {g(b,'busy'):4d} {g(b,'lvl'):2d} {cpu[1]:3d},{cpu[3]:3d},{cpu[5]:3d}")
