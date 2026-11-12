// SPDX-License-Identifier: BSD-2-Clause-Patent
// A loader test after ExitBootServices. This is explicitly NOT the XNU kernel.
// No storage, GIC configuration, CPU power, firmware service or boot variable use.
#include "BootArgs.h"
#include "DiagFont.h"
typedef unsigned char U8;
typedef unsigned long long U64;
static const U64 Font[] = GLYPH_FONT;
static volatile UINT32 *Pixels;
static U64 Width, Height, Stride;

static U64 reg_counter(void) { U64 value; __asm__ volatile("isb; mrs %0, cntpct_el0" : "=r"(value)); return value; }
static U64 load64(const U8 *p) { U64 n=0; for (unsigned i=0;i<8;i++) n|=(U64)p[i]<<(i*8); return n; }
static UINT32 load32(const U8 *p) { return (UINT32)load64((const U8[8]){p[0],p[1],p[2],p[3],0,0,0,0}); }
static int equal(const U8 *p, unsigned length, const char *s) {
  unsigned i=0; while (s[i]) { if (i>=length || p[i]!=(U8)s[i]) return 0; i++; }
  return i<length && p[i]==0;
}
static void line(const char *text, unsigned row, UINT32 color) {
  U64 x=32, y=48+(U64)row*64;
#if HANDOFF_QEMU
  for (unsigned i=0;text[i];i++) *(volatile UINT32 *)0x9000000=(U8)text[i];
  *(volatile UINT32 *)0x9000000='\n';
#endif
  for (unsigned i=0;text[i];i++) {
    unsigned ch=(U8)text[i]; if (ch<32 || ch>126) continue;
    if (x+24>Width || y+48>Height) break;
    for (unsigned gy=0;gy<48;gy++) for (unsigned gx=0;gx<24;gx++)
      Pixels[(y+gy)*Stride+x+gx]=0xff101820;
    U64 glyph=Font[ch-32];
    for (unsigned gy=0;gy<12;gy++) {
      U64 bits=gy<6 ? (glyph>>32)>>(gy*5) : (glyph&0xffffffffULL)>>((gy-6)*5);
      for (unsigned gx=0;gx<5;gx++) if ((bits>>gx)&1)
        for (unsigned dy=0;dy<4;dy++) for (unsigned dx=0;dx<4;dx++)
          Pixels[(y+gy*4+dy)*Stride+x+gx*4+dx]=color;
    }
    x+=24;
  }
  __asm__ volatile("dsb sy" ::: "memory");
}
static void hexline(const char *label, U64 value, unsigned row) {
  char buffer[96]; unsigned n=0;
  while (label[n] && n<70) { buffer[n]=label[n]; n++; }
  for (int shift=60;shift>=0;shift-=4) buffer[n++]="0123456789ABCDEF"[(value>>shift)&15];
  buffer[n]=0; line(buffer,row,0xffffffff);
}
static void stop(const char *reason) {
  line(reason,11,0xffff5555);
  for (;;) __asm__ volatile("wfe");
}

// Bounded, read-only ADT traversal. The loader-owned tree is never changed.
typedef struct { const U8 *tree; U64 size, offset, frequency; unsigned seen, nodes; U64 dram_base, dram_size, ram_base, ram_size; } TREE;
static int walk(TREE *t, unsigned depth, unsigned parent, U64 memory_size) {
  if (depth>8 || ++t->nodes>64 || t->offset+8>t->size) return 0;
  unsigned props=load32(t->tree+t->offset), children=load32(t->tree+t->offset+4), kind=0;
  t->offset+=8;
  if (props>64 || children>16) return 0;
  for (unsigned i=0;i<props;i++) {
    if (t->offset+36>t->size) return 0;
    const U8 *key=t->tree+t->offset; unsigned length=load32(key+32);
    t->offset+=36;
    if (length>0x10000 || t->offset+((length+3)&~3U)>t->size) return 0;
    const U8 *value=t->tree+t->offset;
    if (equal(key,32,"name")) {
      if (depth==0 && equal(value,length,"device-tree")) { kind=1;t->seen|=1; }
      if (parent==1 && equal(value,length,"chosen")) { kind=2;t->seen|=2; }
      if (parent==1 && equal(value,length,"cpus")) { kind=3;t->seen|=4; }
      if (parent==3 && equal(value,length,"cpu0")) { kind=4;t->seen|=8; }
      if (parent==1 && equal(value,length,"arm-io")) { kind=5;t->seen|=16; }
      if (parent==5 && equal(value,length,"intc")) { kind=6;t->seen|=32; }
      if (parent==2 && equal(value,length,"memory-map")) { kind=7; }
    }
#if HANDOFF_RAMDISK
    if (kind==7 && equal(key,32,"RAMDisk")) {
      if (length!=16 || (t->seen&4096)) return 0;
      t->ram_base=load64(value);t->ram_size=load64(value+8);t->seen|=4096;
    }
#endif
    if (kind==2 && equal(key,32,"darwinboot-memory-size")) {
      if (length!=8 || load64(value)!=memory_size) return 0;
      t->seen|=64;
    }
#if HANDOFF_OWNED_DRAM
    if (kind==2 && equal(key,32,"dram-base")) {
      if (length!=8) return 0;
      t->dram_base=load64(value);t->seen|=512;
    }
    if (kind==2 && equal(key,32,"dram-size")) {
      if (length!=8) return 0;
      t->dram_size=load64(value);t->seen|=1024;
    }
    if (kind==2 && equal(key,32,"darwinboot-owned-dram")) {
      if (length!=8 || load64(value)!=1) return 0;
      t->seen|=2048;
    }
#endif
    if (kind==4 && equal(key,32,"timebase-frequency")) {
      if (length!=4) return 0;
      t->frequency=load32(value); t->seen|=128;
    }
    if (kind==4 && equal(key,32,"compatible")) {
      if (!equal(value,length,"arm,cortex-a510")) return 0;
      t->seen|=256;
    }
    t->offset+=(length+3)&~3U;
  }
  for (unsigned i=0;i<children;i++) if (!walk(t,depth+1,kind,memory_size)) return 0;
  return 1;
}

void probe_main(DARWIN_BOOT_ARGS *args) {
  U64 sctlr,el,frequency;
  __asm__ volatile("mrs %0, sctlr_el1" : "=r"(sctlr));
  __asm__ volatile("mrs %0, CurrentEL" : "=r"(el));
  __asm__ volatile("mrs %0, cntfrq_el0" : "=r"(frequency));
  // Validate the pinned physical display before any framebuffer write.
#if HANDOFF_QEMU
  if (!args->Video[0] || args->Video[3]<800 || args->Video[4]<600 || args->Video[5]!=32) for (;;) __asm__ volatile("wfe");
#else
  if (args->Video[0]!=0xb8000000 || args->Video[3]!=2960 || args->Video[4]!=1848 || args->Video[2]!=11840 || args->Video[5]!=32)
    for (;;) __asm__ volatile("wfe");
#endif
  Pixels=(volatile UINT32 *)args->Video[0]; Width=args->Video[3]; Height=args->Video[4]; Stride=args->Video[2]/4;
  for (U64 y=0;y<Height;y++) for (U64 x=0;x<Width;x++) Pixels[y*Stride+x]=0xff101820;
  line("X910 DARWINBOOT HANDOFF TEST - NOT XNU",0,0xffeeeeee);
  if (args->Revision!=2 || args->Version!=2 || args->MemorySize!=0x20000000 || args->MemorySizeActual!=args->MemorySize)
    stop("FAIL: BOOT_ARGS ABI OR WINDOW");
  if (el!=4 || (sctlr&0x1005)!=0) stop("FAIL: EL1 / MMU / CACHE STATE");
  U64 end=args->PhysicalBase+args->MemorySize;
  if (end<args->PhysicalBase || (U64)args<args->PhysicalBase || (U64)args+sizeof(*args)>end || args->TopOfKernelData>end)
    stop("FAIL: BOOT_ARGS OUTSIDE OWNED RAM");
  if (args->DeviceTree<args->VirtualBase) stop("FAIL: ADT VIRTUAL ADDRESS");
  U64 offset=args->DeviceTree-args->VirtualBase;
  if (offset>=args->MemorySize || args->DeviceTreeLength>args->MemorySize-offset) stop("FAIL: ADT OUTSIDE OWNED RAM");
  TREE tree={0};
  tree.tree=(const U8 *)(args->PhysicalBase+offset);tree.size=args->DeviceTreeLength;
  unsigned expected_seen=511;
#if HANDOFF_OWNED_DRAM
  expected_seen=4095;
#endif
#if HANDOFF_RAMDISK
  expected_seen|=4096;
#endif
  if (!walk(&tree,0,0,args->MemorySize) || tree.offset!=tree.size || tree.seen!=expected_seen) stop("FAIL: X910 ADT CONTRACT");
#if HANDOFF_OWNED_DRAM
  if (tree.dram_base!=args->PhysicalBase || tree.dram_size!=args->MemorySize) stop("FAIL: OWNED DRAM DOES NOT MATCH BOOT_ARGS");
  line("PASS: OWNED DRAM MATCHES BOOT_ARGS",8,0xff55ff99);
#endif
#if HANDOFF_RAMDISK
  if (tree.ram_size!=1048576 || tree.ram_base<args->PhysicalBase ||
      tree.ram_base>end || tree.ram_size>end-tree.ram_base ||
      tree.ram_base+tree.ram_size>args->TopOfKernelData) stop("FAIL: RAMDISK RANGE");
  const U8 *disk=(const U8 *)tree.ram_base;
  const char marker[]="X910 RAMDISK TRANSPORT PROBE - NO FILESYSTEM OR IPADOS\n";
  U64 marker_size=sizeof(marker)-1;
  for (U64 i=0;i<tree.ram_size;i++) {
    U8 expected=0;
    if (i<marker_size) expected=(U8)marker[i];
    if (i>=tree.ram_size-marker_size) expected=(U8)marker[i-(tree.ram_size-marker_size)];
    if (disk[i]!=expected) stop("FAIL: RAMDISK CONTENT");
  }
  line("PASS: RAMDISK RANGE AND ALL CONTENT",13,0xff55ff99);
#endif
#if !HANDOFF_QEMU
  if (frequency!=tree.frequency || frequency!=19200000) stop("FAIL: ADT TIMER FREQUENCY");
#endif
  line("PASS: EXECUTING AFTER EXITBOOTSERVICES",1,0xff55ff99);
  line("PASS: EL1 - MMU AND CACHES OFF",2,0xff55ff99);
  line("PASS: 512 MIB WINDOW AND X910 ADT",3,0xff55ff99);
  hexline("OWNED RAM PA 0X",args->PhysicalBase,4);
  hexline("BOOT_ARGS PA 0X",(U64)args,5);
  hexline("COUNTER HZ   0X",frequency,6);
  U64 start=reg_counter(), now=start;
  unsigned loops=0;
  while (now-start<frequency && ++loops<100000000) now=reg_counter();
  if (now-start<frequency) stop("FAIL: ARCHITECTURAL COUNTER STALLED");
  line("PASS: ARCHITECTURAL COUNTER ADVANCES",7,0xff55ff99);
  line("NO XNU KERNEL OR IPADOS USERLAND RUNNING",9,0xffffcc66);
  line("PHOTO THIS SCREEN. THEN RETURN TO TWRP.",10,0xffeeeeee);
  // A changing counter confirms that execution continues after the PASS screen.
  for (;;) {
    U64 tick=reg_counter();
    hexline("LIVE COUNTER 0X",tick,12);
    while (reg_counter()-tick<frequency/2) __asm__ volatile("yield");
  }
}
