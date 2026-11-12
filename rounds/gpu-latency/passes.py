"""Turnip passes of backboardd from the decoded frames.trace (latency.frontend.jsonl): mode, size, GPU elapsed, per window.
usage: passes.py latency.frontend.jsonl t0_s t1_s"""
import json,sys,collections,statistics as st
path=sys.argv[1];t0=float(sys.argv[2])*1e6;t1=float(sys.argv[3])*1e6
P=[];C=[];K=[]
for l in open(path):
    if '"gpu_pass"' in l[:20]:
        e=json.loads(l)
        if t0<=e['us']<=t1:P.append(e)
    elif '"command_summary"' in l[:30]:
        e=json.loads(l)
        if t0<=(e.get('committed_us') or 0)<=t1:C.append(e)
    elif '"kernel_submit"' in l[:30]:
        e=json.loads(l)
        if t0<=e['us']<=t1:K.append(e)
print('passes',len(P),'stamped',sum(1 for p in P if p.get('gpu_elapsed_us') is not None),'commands',len(C),'kernel submits',len(K))
print('keys',sorted(P[0].keys()) if P else None)
bymode=collections.defaultdict(list)
for p in P:bymode[p['mode']].append(p)
for m,v in sorted(bymode.items()):
    el=[p['gpu_elapsed_us'] for p in v if p.get('gpu_elapsed_us') is not None]
    print(f'mode {m}: passes {len(v)} gpu total {sum(el)/1000:.1f} ms mean {st.mean(el) if el else 0:.0f} us; sizes {collections.Counter((p["width"],p["height"]) for p in v).most_common(6)}')
# size classes
cls=collections.defaultdict(list)
for p in P:
    w,h=p['width'],p['height'];px=w*h
    k='fullscreen(>=2.5M px)' if px>=2500000 else 'large(0.5-2.5M)' if px>=500000 else 'medium(50k-0.5M)' if px>=50000 else 'small(<50k)'
    cls[(k,p['mode'])].append(p)
tot=sum(p.get('gpu_elapsed_us') or 0 for p in P)
print(f'total pass GPU {tot/1000:.1f} ms in window')
for k,v in sorted(cls.items(),key=lambda kv:-sum(p.get('gpu_elapsed_us') or 0 for p in kv[1])):
    el=[p.get('gpu_elapsed_us') or 0 for p in v]
    print(f'  {k[0]:22s} mode {k[1]}: n {len(v):5d} gpu {sum(el)/1000:8.1f} ms ({100*sum(el)/max(tot,1):4.1f}%) mean {st.mean(el):6.0f} us p90 {sorted(el)[int(len(el)*.9)]:6.0f} draws mean {st.mean(p["draws"] for p in v):.1f} kpx mean {st.mean(p["kpx"] for p in v):.0f}')
if C:
    pp=[c['passes'] for c in C];dr=[c['draws'] for c in C];kp=[c['kpx'] for c in C];bl=[c['blits'] for c in C]
    lat=[c['completed_us']-c['scheduled_us'] for c in C if c.get('completed_us') and c.get('scheduled_us')]
    sch=[c['scheduled_us']-c['committed_us'] for c in C if c.get('scheduled_us') and c.get('committed_us')]
    enc=[c['committed_us']-c['created_us'] for c in C if c.get('committed_us') and c.get('created_us')]
    print(f'commands: passes/cmd mean {st.mean(pp):.1f} p90 {sorted(pp)[int(len(pp)*.9)]}; draws mean {st.mean(dr):.0f}; kpx mean {st.mean(kp):.0f} (fullscreen=5470); blits mean {st.mean(bl):.1f}')
    print(f'  created->committed median {st.median(enc)/1000:.1f} ms p90 {sorted(enc)[int(len(enc)*.9)]/1000:.1f}; committed->scheduled median {st.median(sch)/1000:.2f} p90 {sorted(sch)[int(len(sch)*.9)]/1000:.2f}; scheduled->completed median {st.median(lat)/1000:.2f} p90 {sorted(lat)[int(len(lat)*.9)]/1000:.2f} ms')
if K:
    print('kernel submit: call_us median',st.median(k['call_us'] for k in K),'sync_wait_us>0:',sum(1 for k in K if k['sync_wait_us']),'space_wait>0:',sum(1 for k in K if k['space_wait_us']))
