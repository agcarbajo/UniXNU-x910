"""Join backboardd's Turnip passes (frames.trace, always-on-counter us) to its GPU jobs (kernel.rings.txt T rows, ticks/19.2), and
read the job timeline: in-pass vs between-pass GPU time per job, CP idle while work pending, other pids interleaving, ring at submit,
GPU level at submit. usage: jobs.py <diag dir> t0_s t1_s"""
import json,sys,bisect,collections,statistics as st
D=sys.argv[1];t0=float(sys.argv[2])*1e6;t1=float(sys.argv[3])*1e6
P=[]
for l in open(D+'/latency.frontend.jsonl'):
    if '"gpu_pass"' in l[:20]:
        e=json.loads(l)
        if e.get('gpu_begin_us') and e.get('gpu_end_us'):P.append((e['gpu_begin_us'],e['gpu_end_us'],e['width']*e['height'],e['mode'],e['draws']))
P=[p for p in P if t0-2e6<=p[0]+67e6<=t1+2e6] or P
P.sort()
# Turnip's pass stamps run 0.16 % slow against the CP job stamps (fit of stamps vs CPU record time): map them linearly onto the T
# clock, scanning the offset for the most passes inside backboardd jobs (lat1: a=1.0016, 96 % of passes contained).
import itertools
Tb=sorted((int(l.split()[4])/19.2,int(l.split()[5])/19.2) for l in open(D+'/files/kernel.rings.txt') if l.startswith('T ') and int(l.split()[8])==63)
tsb=[x[0] for x in Tb];g0=P[0][0]
def contained(a,b):
    c=0
    for x in P[::4]:
        bx=g0+(x[0]-g0)*a+b;i=bisect.bisect_right(tsb,bx)-1
        if i>=0 and Tb[i][0]<=bx and g0+(x[1]-g0)*a+b<=Tb[i][1]+5:c+=1
    return c
best=max(((contained(a,b),a,b) for a in (1.0015,1.0016,1.0017) for b in range(-1000000,1000001,2000)))
best=max(((contained(best[1],b),best[1],b) for b in range(best[2]-2000,best[2]+2001,100)))
A,Bo=best[1],best[2]
P=[(g0+(x[0]-g0)*A+Bo,g0+(x[1]-g0)*A+Bo)+tuple(x[2:]) for x in P]
print(f'pass clock map a={A} b={Bo} us: {best[0]*4} of {len(P)} passes inside backboardd jobs (sampled)')
pb=[p[0] for p in P]
T=[]
for l in open(D+'/files/kernel.rings.txt'):
    p=l.split()
    if p and p[0]=='T' and len(p)>=16:
        T.append(dict(fence=int(p[1]),submit=int(p[3]),s=int(p[4])/19.2,e=int(p[5])/19.2,level=int(p[6]),pid=int(p[8]),seen=int(p[9]),ring=int(p[10]),prio=int(p[11])-1,cpring=int(p[13]),flight=int(p[14])))
T=[t for t in T if t['e']>=t['s']>0];T.sort(key=lambda t:t['s'])
d=sorted(t['submit']-t['s'] for t in T);off=d[len(d)*99//100]
for t in T:t['S']=t['s']+off;t['E']=t['e']+off
W=[t for t in T if t0<=t['submit']<=t1];B=[t for t in W if t['pid']==63]
inpass=[];gaps=[];npass=[];full=[]
for t in B:
    i=bisect.bisect_left(pb,t['s']-1);sp=0;n=0;nf=0
    while i<len(P) and P[i][0]<=t['e']+1:
        sp+=P[i][1]-P[i][0];n+=1;nf+=P[i][2]>=2500000;i+=1
    dur=t['e']-t['s'];inpass.append((dur,sp,n,nf))
dur=[x[0] for x in inpass];sp=[x[1] for x in inpass]
print(f'backboardd jobs {len(B)}: GPU per job mean {st.mean(dur)/1000:.2f} ms median {st.median(dur)/1000:.2f} p90 {sorted(dur)[len(dur)*9//10]/1000:.2f}; in passes {sum(sp)/sum(dur)*100:.0f} % ({st.mean(sp)/1000:.2f} ms), between passes {st.mean(d0-s0 for d0,s0 in zip(dur,sp))/1000:.2f} ms; passes/job {st.mean(x[2] for x in inpass):.1f}, full-screen passes/job {st.mean(x[3] for x in inpass):.2f}')
for lo,hi in ((0,4e3),(4e3,8e3),(8e3,16e3),(16e3,1e9)):
    sel=[x for x in inpass if lo<=x[0]<hi]
    if sel:print(f'  jobs {lo/1e3:.0f}-{min(hi,99e3)/1e3:.0f} ms: n {len(sel):4d} in-pass {st.mean(x[1] for x in sel)/1000:5.2f} ms of {st.mean(x[0] for x in sel)/1000:5.2f}; passes {st.mean(x[2] for x in sel):4.1f} full-screen {st.mean(x[3] for x in sel):4.2f}')
# timeline: CP idle while some job was pending (submitted, not started), across all pids
ev=sorted(W,key=lambda t:t['S']);idle=0.0;busy=0.0;cur=None
for t in ev:
    if cur is None:cur=[t['S'],t['E']];continue
    if t['S']>cur[1]:
        busy+=cur[1]-cur[0]
        # gap cur end -> t start: pending part = after t submitted
        pend=t['S']-max(cur[1],t['submit'])
        if pend>0:idle+=pend
        cur=[t['S'],t['E']]
    else:cur[1]=max(cur[1],t['E'])
busy+=cur[1]-cur[0]
span=(t1-t0)
print(f'window {span/1e6:.0f} s: GPU busy (stamped jobs, union) {busy/1e3:.0f} ms = {100*busy/span:.1f} %; CP idle while a job was already submitted {idle/1e3:.1f} ms total')
q=[t['S']-t['submit'] for t in B];print(f'backboardd submit->CP start (calibrated, >=0): median {st.median(q)/1000:.2f} p90 {sorted(q)[len(q)*9//10]/1000:.2f} p99 {sorted(q)[len(q)*99//100]/1000:.2f} ms')
# interleaving: other-pid jobs starting between consecutive backboardd jobs
inter=collections.Counter();Bs=sorted(B,key=lambda t:t['S'])
others=[t for t in W if t['pid']!=63]
for a,b in zip(Bs,Bs[1:]):
    for o in others:
        if a['E']<=o['S']<b['S']:inter[o['pid']]+=1
print('other-pid jobs running between consecutive backboardd jobs:',dict(inter),' total other jobs',len(others),'GPU ms',round(sum(o['E']-o['S'] for o in others)/1000,1))
print('rings: backboardd ring',collections.Counter(t['ring'] for t in B),'| CP ring at submit (backboardd)',collections.Counter(t['cpring'] for t in B),'| switch in flight at submit',sum(t['flight'] for t in W))
lv=collections.Counter(t['level'] for t in B);print('GPU level at submit (backboardd jobs):',dict(sorted(lv.items())),'(level 7 = 615 MHz, 8 = 680 MHz)')
w=collections.Counter();[w.__setitem__(t['level'],w[t['level']]+(t['e']-t['s'])) for t in B];tot=sum(w.values())
print('GPU time by level at submit:',{k:f'{100*v/tot:.0f}%' for k,v in sorted(w.items())})
# one heavy and one typical job, pass by pass (offset from job start, duration, size, mode 0 GMEM/2 sysmem, draws), gaps between passes
if len(sys.argv)>4:
    for want in (19e3,12e3):
        j=min((t for t in B),key=lambda t:abs((t['e']-t['s'])-want))
        i=bisect.bisect_left(pb,j['s']-1);prev=j['s'];print(f"\njob fence {j['fence']} at {j['submit']/1e6:.3f}s GPU {(j['e']-j['s'])/1000:.2f} ms level {j['level']}")
        while i<len(P) and P[i][0]<=j['e']+1:
            b,e,px,m,dr=P[i][:5];print(f"  +{(b-j['s'])/1000:6.2f} gap {(b-prev)/1000:5.2f} pass {(e-b)/1000:5.2f} ms {px/1e6:5.2f} Mpx mode {m} draws {dr}");prev=e;i+=1
        print(f"  tail gap {(j['e']-prev)/1000:.2f} ms")
