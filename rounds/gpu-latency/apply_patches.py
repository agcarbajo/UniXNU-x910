"""Builds the proposed changes on the scratch copies (src/b) and writes unified diffs to patches/. Never touches the build tree."""
import pathlib,subprocess,sys
S=pathlib.Path(__file__).resolve().parent
B=S/'src/b'
def edit(rel,old,new,count=1):
    p=B/rel;t=p.read_text()
    n=t.count(old)
    if n!=count:sys.exit(f'{rel}: expected {count} match(es), found {n}: {old[:80]!r}')
    p.write_text(t.replace(old,new))
DISP='UniXNU-ipados27/drivers/GopFramebuffer/NativeLegacyDisplay.cpp'
SUBH='UniXNU-ipados27/drivers/Adreno740/NativeAdrenoSubmit.h'
SUBC='UniXNU-ipados27/drivers/Adreno740/NativeAdrenoSubmit.cpp'
PUB='UniXNU-ipados27/drivers/Adreno740/NativeAdrenoPublish.cpp'
GPP='UniXNU-x910-ipados27/package/GpuPowerProbe.cpp'
for rel in (DISP,SUBH,SUBC,PUB,GPP):(B/rel).write_text((S/'src/a'/rel).read_text())
patches={}
# ---------------------------------------------------------------- 01: W rows: done = latch (fixes the blank-frame shift of `offer`)
edit(DISP,"""        shownSlot=pendingSlot;pendingSlot=-1;
        stat(10);note(5,shownSlot,latchRequest);
""","""        shownSlot=pendingSlot;pendingSlot=-1;
        stat(10);note(5,shownSlot,latchRequest);
        // The swap timeline (LegacyDisplayProbe native_legacy_swap_stage): a direct flip ends at its latch. Without this stage 2 no
        // flipped swap was ever done, so a blank frame's stage 2 marked the oldest flipped swap instead of the blank one, the blank swap
        // kept offered=0 and took the next flip: every later W row's offer= was the flip of the swap 1 (launch2) or 2 (launch1) after it.
        native_legacy_swap_stage(2);
""")
subprocess.run(['diff','-u',str(S/'src/a'/DISP),str(B/DISP)],stdout=open(S/'patches/01-wrow-latch-done.diff','w'))
pathlib.Path(S/'src/b1.cpp').write_text((B/DISP).read_text())
# ---------------------------------------------------------------- 02: owner-scoped, ring-local, lock-free fence target (sheng-gpu-dcvs=3)
edit(SUBH,"""    int32_t next_owner_=0;
""","""    int32_t next_owner_=0;
    /* The newest fence each submitting process was handed and its ring, for scanout (written under the publish lock, read without it). */
    struct OwnerFence {uint32_t pid,fence;uint8_t ring;};
    OwnerFence owner_fences_[16]={};
    void noteOwnerFence(uint32_t pid,uint32_t fence,uint8_t ring);
""")
edit(SUBH,"""    /* Global completed prefix for scanout: later completions on another ring cannot skip pending work. */
    bool fenceProgress(uint32_t *submitted,uint32_t *retired,uint32_t *rings=nullptr);
""","""    /* Global completed prefix for scanout: later completions on another ring cannot skip pending work. */
    bool fenceProgress(uint32_t *submitted,uint32_t *retired,uint32_t *rings=nullptr);
    /* Without the publish lock, for scanout: the newest fence process `pid` was handed and the ring it went to (false: none recorded). */
    bool ownerFence(uint32_t pid,uint32_t *fence,unsigned *ring) const;
    /* Without the publish lock: 1 when ring `index` has written `fence` or a later one, 0 not yet, -1 unknown (not attached, poisoned,
     * or a fence that ring never handed out, as after a restart renumbered the replayed jobs). *done: the ring's word. */
    int fencePassed(uint32_t fence,unsigned index,uint32_t *done);
    /* A restart renumbers replayed jobs: forget the owners' fences (scanout falls back to the global prefix until the next submit). */
    void forgetOwnerFences() {for(auto &o:owner_fences_)__atomic_store_n(&o.fence,0u,__ATOMIC_RELEASE);}
""")
edit(SUBC,"""bool NativeAdrenoSubmit::fenceProgress(uint32_t *submitted,uint32_t *retired,uint32_t *rings)
{""","""void NativeAdrenoSubmit::noteOwnerFence(uint32_t pid,uint32_t fence,uint8_t ring)
{
    if(!pid || !fence)return;
    OwnerFence *pick=&owner_fences_[0];
    for(auto &o:owner_fences_) {
        if(o.pid==pid){pick=&o;break;}
        if(!o.fence || (pick->fence && (int32_t)(o.fence-pick->fence)<0))pick=&o;   /* else a free slot or the stalest */
    }
    if(pick->pid!=pid){__atomic_store_n(&pick->fence,0u,__ATOMIC_RELEASE);__atomic_store_n(&pick->pid,pid,__ATOMIC_RELEASE);}
    pick->ring=ring;
    __atomic_store_n(&pick->fence,fence,__ATOMIC_RELEASE);   /* the ring before the fence: a reader that sees the fence sees its ring */
}
bool NativeAdrenoSubmit::ownerFence(uint32_t pid,uint32_t *fence,unsigned *ring) const
{
    if(!pid || !fence || !ring)return false;
    for(const auto &o:owner_fences_) {
        if(__atomic_load_n(&o.pid,__ATOMIC_ACQUIRE)!=pid)continue;
        const uint32_t f=__atomic_load_n(&o.fence,__ATOMIC_ACQUIRE);
        const unsigned r=o.ring;
        if(!f || __atomic_load_n(&o.pid,__ATOMIC_ACQUIRE)!=pid)return false;   /* the slot changed hands meanwhile */
        *fence=f;*ring=r;return true;
    }
    return false;
}
int NativeAdrenoSubmit::fencePassed(uint32_t fence,unsigned index,uint32_t *done)
{
    if(done)*done=0;
    if(!attached_ || poisoned_ || !fence || index>=(ring_count_?ring_count_:1))return -1;
    NativeAdrenoRing *const r=ring(index);
    uint32_t value=0;
    if(!r || r->fenceValue(&value))return -1;
    if(done)*done=value;
    if((int32_t)(fence-r->lastSubmitted())>0)return -1;
    return (int32_t)(value-fence)>=0?1:0;
}
bool NativeAdrenoSubmit::fenceProgress(uint32_t *submitted,uint32_t *retired,uint32_t *rings)
{""")
edit(SUBC,"""    ++stats_.submissions;
    if(outstanding()>stats_.peak_jobs)stats_.peak_jobs=outstanding();
    *fence=value;
""","""    ++stats_.submissions;
    if(outstanding()>stats_.peak_jobs)stats_.peak_jobs=outstanding();
    *fence=value;
    noteOwnerFence(uint32_t(job->owner),value,uint8_t(index));
""")
# recover(): forget owner fences before replaying (replays renumber)
edit(SUBC,"""    const bool stranded=stranded_;
    stranded_=false;last_stranded_=stranded;
""","""    const bool stranded=stranded_;
    stranded_=false;last_stranded_=stranded;
    forgetOwnerFences();
""")
edit(PUB,"""extern "C" bool native_adreno_fences(uint32_t *submitted,uint32_t *retired)
{
    return native_adreno_fences_detail(submitted,retired,nullptr);
}""","""extern "C" bool native_adreno_fences(uint32_t *submitted,uint32_t *retired)
{
    return native_adreno_fences_detail(submitted,retired,nullptr);
}
/* For scanout, without the publish lock (sheng-gpu-dcvs=3): the newest fence `pid` was handed and the ring it went to. A display that
 * reads its producer's surface waits for that producer's own work, not for what other processes or the other ring hold. */
extern "C" bool native_adreno_owner_fence(uint32_t pid,uint32_t *fence,uint32_t *ring)
{
    if(!g.published || !g.submit || !fence || !ring)return false;
    unsigned r=0;
    if(!g.submit->ownerFence(pid,fence,&r))return false;
    *ring=r;return true;
}
/* Without the publish lock: 1 when `ring` has written `fence`, 0 not yet, -1 unknown (the caller then uses native_adreno_fences). */
extern "C" int native_adreno_fence_passed(uint32_t fence,uint32_t ring,uint32_t *done)
{
    if(!g.published || !g.submit)return -1;
    return g.submit->fencePassed(fence,ring,done);
}""")
# display side
edit(DISP,"""extern "C" bool native_adreno_fences_detail(uint32_t *,uint32_t *,uint32_t *) __attribute__((weak_import));
// The swap lifecycle""","""extern "C" bool native_adreno_fences_detail(uint32_t *,uint32_t *,uint32_t *) __attribute__((weak_import));
// sheng-gpu-dcvs=3 (Adreno740 NativeAdrenoPublish.cpp): the swapping process's own newest GPU fence and its ring, read without the GPU lock.
extern "C" bool native_adreno_owner_fence(uint32_t pid,uint32_t *fence,uint32_t *ring) __attribute__((weak_import));
extern "C" int native_adreno_fence_passed(uint32_t fence,uint32_t ring,uint32_t *done) __attribute__((weak_import));
extern "C" int proc_selfpid(void);
// The swap lifecycle""")
edit(DISP,"""    struct FenceAt {const OriginalLegacySwapRequest *request;uint32_t target;};
    FenceAt fenceAt[8]={};unsigned fenceAtNext=0;
    void noteValidatedFence(const OriginalLegacySwapRequest *request) {
        if(nativeCachedArg(gArgPerfProfile)!=2 || !&native_adreno_fences)return;
        uint32_t submitted=0,retired=0;
        if(!native_adreno_fences(&submitted,&retired))return;
        for(FenceAt &f: fenceAt) if(f.request==request){f.target=submitted;return;}
        fenceAt[fenceAtNext++&7]={request,submitted};
    }
    bool validatedFence(const OriginalLegacySwapRequest *request,uint32_t *target) {
        for(FenceAt &f: fenceAt) if(f.request==request){*target=f.target;f.request=nullptr;return true;}
        return false;
    }""","""    // sheng-gpu-dcvs=3: the target is the newest submission of the process that submits the swap (the compositor, the surface's only
    // writer; its command buffer was submitted before the scheduled handler that submits the swap), checked on that submission's own
    // ring without the GPU lock. Work other processes submitted after it, the other ring's queued jobs and a busy GPU lock no longer
    // hold the flip. A process that has no recorded fence (or a kernel thread) falls back to the =2 global capture. `ring` is the
    // submission's ring + 1, kGlobalPrefix (0) the global prefix: zero is the default of a zero-allocated IOKit object (no initializer).
    static constexpr uint32_t kGlobalPrefix=0;
    struct FenceAt {const OriginalLegacySwapRequest *request;uint32_t target,ring;};
    FenceAt fenceAt[8]={};unsigned fenceAtNext=0;
    void noteValidatedFence(const OriginalLegacySwapRequest *request) {
        const unsigned mode=nativeCachedArg(gArgPerfProfile);
        if(mode<2)return;
        uint32_t target=0,ring=kGlobalPrefix;
        const int pid=mode==3 && &native_adreno_owner_fence && &native_adreno_fence_passed?proc_selfpid():0;
        if(pid>0 && native_adreno_owner_fence(uint32_t(pid),&target,&ring) && target)ring+=1;
        else {
            uint32_t submitted=0,retired=0;ring=kGlobalPrefix;
            if(!&native_adreno_fences || !native_adreno_fences(&submitted,&retired))return;
            target=submitted;
        }
        for(FenceAt &f: fenceAt) if(f.request==request){f.target=target;f.ring=ring;return;}
        fenceAt[fenceAtNext++&7]={request,target,ring};
    }
    bool validatedFence(const OriginalLegacySwapRequest *request,uint32_t *target,uint32_t *ring) {
        for(FenceAt &f: fenceAt) if(f.request==request){*target=f.target;*ring=f.ring;f.request=nullptr;return true;}
        return false;
    }
    uint32_t fenceRing,fenceEarly;bool fenceHasEarly;   // zero-allocated: fenceRing starts at kGlobalPrefix""")
edit(DISP,"""        if(fenceFor!=request) {
            fenceFor=request;fenceTarget=0;fenceSince=0;fenceCaptured=false;fenceSlow=false;
        }
        uint32_t submitted=0,retired=0,detail[3]={0,0,4};
        // Preserve the CPU-only backend when no GPU fence interface is linked.
        if(!&native_adreno_fences_detail && !&native_adreno_fences) {
            gpuTraceEvent(GpuTraceDisplayFence,0,traceId(request),0,0,0,0,0,0,0,4);return true;
        }
        const bool known=&native_adreno_fences_detail?native_adreno_fences_detail(&submitted,&retired,detail):
            (&native_adreno_fences && native_adreno_fences(&submitted,&retired));
        if(known && !fenceCaptured) {
            uint32_t early=0;
            fenceTarget=validatedFence(request,&early) && int32_t(submitted-early)>=0 ? early : submitted;fenceCaptured=true;
        }
        if(known && int32_t(retired-fenceTarget)>=0) {""","""        if(fenceFor!=request) {
            fenceFor=request;fenceTarget=0;fenceSince=0;fenceCaptured=false;fenceSlow=false;
            fenceHasEarly=validatedFence(request,&fenceEarly,&fenceRing);
            if(fenceHasEarly && fenceRing!=kGlobalPrefix){fenceTarget=fenceEarly;fenceCaptured=true;}
            else fenceRing=kGlobalPrefix;
        }
        uint32_t submitted=0,retired=0,detail[3]={0,0,4};
        // Preserve the CPU-only backend when no GPU fence interface is linked.
        if(!&native_adreno_fences_detail && !&native_adreno_fences) {
            gpuTraceEvent(GpuTraceDisplayFence,0,traceId(request),0,0,0,0,0,0,0,4);return true;
        }
        bool known=false;
        if(fenceRing!=kGlobalPrefix) {
            // The producer's own fence on its own ring (query reason 5 in the trace): no lock, no other process's work.
            uint32_t done=0;
            const int state=native_adreno_fence_passed(fenceTarget,fenceRing-1,&done);
            if(state>=0){known=true;submitted=fenceTarget;retired=state?fenceTarget:fenceTarget-1;detail[(fenceRing-1)&1]=done;detail[2]=5;}
            else {fenceRing=kGlobalPrefix;fenceCaptured=false;}   // unknown (a restart renumbered it): the global prefix as before
        }
        if(fenceRing==kGlobalPrefix) {
            known=&native_adreno_fences_detail?native_adreno_fences_detail(&submitted,&retired,detail):
                (&native_adreno_fences && native_adreno_fences(&submitted,&retired));
            if(known && !fenceCaptured) {
                fenceTarget=fenceHasEarly && int32_t(submitted-fenceEarly)>=0 ? fenceEarly : submitted;fenceCaptured=true;
            }
        }
        if(known && int32_t(retired-fenceTarget)>=0) {""")
# GPU governor: =3 keeps the frame-aware policy of =2
edit(GPP,"""    const bool frameAware = bootArg("sheng-gpu-dcvs", 0) == 2;""","""    const bool frameAware = bootArg("sheng-gpu-dcvs", 0) >= 2;   // 3 = 2 plus the display's producer-scoped fence (NativeLegacyDisplay)""")
subprocess.run(['diff','-u',str(S/'src/b1.cpp'),str(B/DISP)],stdout=open(S/'patches/02-owner-fence-display.diff','w'))
for rel,name in ((SUBH,'02-owner-fence-submit-h.diff'),(SUBC,'02-owner-fence-submit-cpp.diff'),(PUB,'02-owner-fence-publish.diff')):
    subprocess.run(['diff','-u',str(S/'src/a'/rel),str(B/rel)],stdout=open(S/'patches'/name,'w'))
pathlib.Path(S/'src/gpp2.cpp').write_text((B/GPP).read_text())
pathlib.Path(S/'src/subc2.cpp').write_text((B/SUBC).read_text())
subprocess.run(['diff','-u',str(S/'src/a'/GPP),str(B/GPP)],stdout=open(S/'patches/02-owner-fence-dcvs3.diff','w'))
# ---------------------------------------------------------------- 03: DCVS woken by the first submission after the idle drop
edit(GPP,"""volatile uint64_t native_gpu_dcvs_log[256][2];
volatile uint32_t native_gpu_dcvs_log_count;""","""volatile uint64_t native_gpu_dcvs_log[256][2];
volatile uint32_t native_gpu_dcvs_log_count;
// X910 lat2: the governor at its idle floor sleeps on this event; the first GPU submission after it wakes it (NativeAdrenoSubmit::submit
// calls native_gpu_dcvs_kick under the publish lock), so the first frame of an animation is voted up within the HFI round trip instead
// of up to one window (8/16 ms) later at the 348 MHz floor. Only arms while idle: one wakeup per idle period, votes stay on this thread.
// [0] wakeups by a submission.
volatile uint32_t native_gpu_dcvs_kicks;""")
edit(GPP,"""uint64_t gpuBusyTicks() {""","""static volatile uint32_t gDcvsIdleArmed;
static int gDcvsWake;
extern "C" void native_gpu_dcvs_kick(void) {
    if (__atomic_exchange_n(&gDcvsIdleArmed, 0u, __ATOMIC_ACQ_REL)) {native_gpu_dcvs_kicks = native_gpu_dcvs_kicks + 1; thread_wakeup((event_t)&gDcvsWake);}
}
uint64_t gpuBusyTicks() {""")
edit(GPP,"""        IOSleep(periodMs ? periodMs : 1);
        const uint64_t busy = gpuBusyTicks(), t = mach_absolute_time();""","""        assert_wait_timeout((event_t)&gDcvsWake, THREAD_UNINT, periodMs ? periodMs : 1, NSEC_PER_MSEC);
        const bool kicked = thread_block(THREAD_CONTINUE_NULL) == THREAD_AWAKENED;
        const uint64_t busy = gpuBusyTicks(), t = mach_absolute_time();""")
edit(GPP,"""        const bool active = busyNs > 0 || gpuRd(A740_CP_RB_RPTR) != gpuRd(A740_CP_RB_WPTR);""","""        const bool active = kicked || busyNs > 0 || gpuRd(A740_CP_RB_RPTR) != gpuRd(A740_CP_RB_WPTR);""")
edit(GPP,"""        if (winNs >= 10000000000ull) {
            native_gpu_dcvs[4] = (uint32_t)(winBusy * 100 / winNs);""","""        __atomic_store_n(&gDcvsIdleArmed, idle ? 1u : 0u, __ATOMIC_RELEASE);
        if (winNs >= 10000000000ull) {
            native_gpu_dcvs[4] = (uint32_t)(winBusy * 100 / winNs);""")
edit(SUBC,"""extern "C" volatile uint32_t native_gpu_dcvs[15] __attribute__((weak_import));""","""extern "C" volatile uint32_t native_gpu_dcvs[15] __attribute__((weak_import));
extern "C" void native_gpu_dcvs_kick(void) __attribute__((weak_import));   /* the board's governor, woken by work after its idle drop */""")
edit(SUBC,"""    noteOwnerFence(uint32_t(job->owner),value,uint8_t(index));
""","""    noteOwnerFence(uint32_t(job->owner),value,uint8_t(index));
    if(&native_gpu_dcvs_kick)native_gpu_dcvs_kick();
""")
subprocess.run(['diff','-u',str(S/'src/gpp2.cpp'),str(B/GPP)],stdout=open(S/'patches/03-dcvs-submit-kick-gpupower.diff','w'))
subprocess.run(['diff','-u',str(S/'src/subc2.cpp'),str(B/SUBC)],stdout=open(S/'patches/03-dcvs-submit-kick-submit.diff','w'))
print('ok');[print(p.name,p.stat().st_size) for p in sorted((S/'patches').glob('*.diff'))]
# Combined per-file diffs (all three changes) and git-style labels (paths relative to each repository root) on every diff.
for rel,name in ((DISP,'all-NativeLegacyDisplay.diff'),(SUBH,'all-NativeAdrenoSubmit.h.diff'),(SUBC,'all-NativeAdrenoSubmit.cpp.diff'),
                 (PUB,'all-NativeAdrenoPublish.diff'),(GPP,'all-GpuPowerProbe.diff')):
    subprocess.run(['diff','-u',str(S/'src/a'/rel),str(B/rel)],stdout=open(S/'patches'/name,'w'))
import re as _re
for d in (S/'patches').glob('*.diff'):
    lines=d.read_text().splitlines(True)
    out=[]
    for l in lines:
        m=_re.match(r'^(---|\+\+\+) (\S+)',l)
        if m:
            path=m.group(2)
            for repo in ('UniXNU-ipados27/','UniXNU-x910-ipados27/'):
                if repo in path:path=path.split(repo,1)[1];break
            else:
                path={'b1.cpp':DISP,'gpp2.cpp':GPP,'subc2.cpp':SUBC}[pathlib.Path(path).name].split('/',1)[1]
            l=f"{m.group(1)} {'a' if m.group(1)=='---' else 'b'}/{path}\n"
        out.append(l)
    d.write_text(''.join(out))
print('labels fixed')
