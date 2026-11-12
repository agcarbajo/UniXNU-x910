"""Passes per GPU job without clock alignment: a Turnip pass is recorded (frames.trace record time) while its command buffer is
encoded, before that buffer's kernel submit; give each pass to the first backboardd kernel_submit at or after its record time, then
compare the passes' summed GPU time (their own stamps, exact durations) with the job's CP duration (T row of the same fence).
usage: jobpasses.py <diag dir> t0_s t1_s"""
import json,sys,bisect,collections,statistics as st
D=sys.argv[1];t0=float(sys.argv[2])*1e6;t1=float(sys.argv[3])*1e6
P=[];K=[]
for l in open(D+'/latency.frontend.jsonl'):
    h=l[:30]
    if '"gpu_pass"' in h:
        e=json.loads(l)
        if e.get('gpu_begin_us') is not None and e.get('gpu_end_us'):P.append((e['us'],e['gpu_end_us']-e['gpu_begin_us'],e['width']*e['height'],e['mode'],e['draws'],e['width'],e['height']))
    elif '"kernel_submit"' in h:
        e=json.loads(l);K.append((e['us'],e['fence']))
K.sort();ku=[k[0] for k in K]
T={}
for l in open(D+'/files/kernel.rings.txt'):
    p=l.split()
    if p and p[0]=='T' and len(p)>=16 and int(p[8])==63:T[int(p[1])]=(int(p[3]),(int(p[5])-int(p[4]))/19.2,int(p[6]))
jobs=collections.defaultdict(list)
for p in P:
    i=bisect.bisect_left(ku,p[0])
    if i<len(K):jobs[K[i][1]].append(p)
rows=[]
for f,(sub,dur,lvl) in T.items():
    if not (t0<=sub<=t1):continue
    ps=jobs.get(f,[]);rows.append((dur,sum(p[1] for p in ps),len(ps),sum(1 for p in ps if p[2]>=2500000),ps,f,sub,lvl))
dur=[r[0] for r in rows];inp=[r[1] for r in rows]
print(f'jobs {len(rows)} with passes {sum(1 for r in rows if r[2])}; GPU/job mean {st.mean(dur)/1000:.2f} ms; summed pass time mean {st.mean(inp)/1000:.2f} ms ({100*sum(inp)/sum(dur):.0f} % of job time); passes/job {st.mean(r[2] for r in rows):.1f}; full-screen/job {st.mean(r[3] for r in rows):.2f}')
for lo,hi in ((0,4e3),(4e3,8e3),(8e3,16e3),(16e3,1e9)):
    sel=[r for r in rows if lo<=r[0]<hi]
    if sel:print(f'  jobs {lo/1e3:2.0f}-{min(hi,99e3)/1e3:2.0f} ms: n {len(sel):4d} job {st.mean(r[0] for r in sel)/1000:5.2f} ms, in passes {st.mean(r[1] for r in sel)/1000:5.2f} ms, passes {st.mean(r[2] for r in sel):4.1f}, full-screen {st.mean(r[3] for r in sel):4.2f} (GMEM {st.mean(sum(1 for p in r[4] if p[2]>=2500000 and p[3]==0) for r in sel):4.2f}) full-screen pass ms {st.mean(sum(p[1] for p in r[4] if p[2]>=2500000) for r in sel)/1000:5.2f}')
# what the full-screen passes are: by draws (1 = blit/composite of one layer, many = layer stack)
fs=[p for r in rows for p in r[4] if p[2]>=2500000]
byd=collections.defaultdict(list)
for p in fs:byd[min(p[4],20) if p[4]<20 else 20].append(p[1])
print('full-screen passes by draw count: draws -> n, mean ms, total ms')
for k in sorted(byd):print(f'  {k:2d}{"+" if k==20 else " "} n {len(byd[k]):4d} mean {st.mean(byd[k])/1000:5.2f} total {sum(byd[k])/1000:7.1f}')
ms=[p[1]/ (p[2]/1e6) for p in fs if p[1]>0]
print(f'full-screen pass cost per Mpx: median {st.median(ms)/1000:.3f} ms/Mpx (5.47 Mpx frame)')
heavy=max(rows,key=lambda r:r[0]);print(f'\nheaviest job fence {heavy[5]} at {heavy[6]/1e6:.3f}s: {heavy[0]/1000:.1f} ms, passes {heavy[2]}, in passes {heavy[1]/1000:.1f} ms, level {heavy[7]}')
mid=min(rows,key=lambda r:abs(r[0]-12e3));print(f'typical 12 ms job fence {mid[5]}: passes (ms, WxH, mode, draws):',[(round(p[1]/1000,2),f'{p[5]}x{p[6]}',p[3],p[4]) for p in mid[4]])
