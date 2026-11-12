// SPDX-License-Identifier: BSD-2-Clause-Patent
// Terminal EL1 exception display. No firmware services, device setup or storage.
#include "BootArgs.h"
#include "DiagFont.h"
typedef unsigned long long U64;
static const U64 Font[]=GLYPH_FONT;
struct trace_state { U64 args,frame,bytes,phase; };
static void line(volatile UINT32 *fb,U64 stride,U64 width,U64 height,
                 const char *text,unsigned row,unsigned scale) {
  U64 x=24,y=40+(U64)row*16*scale;
  for(unsigned i=0;text[i];++i) {
    unsigned ch=(unsigned char)text[i];if(ch<32||ch>126)ch='?';
    if(x+6*scale>width||y+12*scale>height)break;
    U64 glyph=Font[ch-32];
    for(unsigned gy=0;gy<12;++gy) {
      U64 bits=gy<6?(glyph>>32)>>(gy*5):(glyph&0xffffffffULL)>>((gy-6)*5);
      for(unsigned gx=0;gx<6;++gx)
        for(unsigned dy=0;dy<scale;++dy)for(unsigned dx=0;dx<scale;++dx)
          fb[(y+gy*scale+dy)*stride+x+gx*scale+dx]=gx<5&&((bits>>gx)&1)?0xffffffff:0xff101820;
    }
    x+=6*scale;
  }
}
static void hex(volatile UINT32 *fb,U64 stride,U64 width,U64 height,
                const char *label,U64 value,unsigned row,unsigned scale) {
  char text[48];unsigned n=0;
  while(label[n]&&n<24){text[n]=label[n];++n;}
  for(int shift=60;shift>=0;shift-=4)text[n++]="0123456789ABCDEF"[(value>>shift)&15];
  text[n]=0;line(fb,stride,width,height,text,row,scale);
}
void trace_fault_display(const struct trace_state *s,U64 esr,U64 elr,U64 far,U64 spsr,U64 sctlr) {
  const DARWIN_BOOT_ARGS *args=(const DARWIN_BOOT_ARGS *)s->args;
  U64 stride=args->Video[2]/4,width=args->Video[3],height=args->Video[4];
  volatile UINT32 *fb=(volatile UINT32 *)s->frame;
  // The only supported inputs are the qualified GOPs; refuse malformed geometry.
  if(!fb||width<640||height<480||stride<width||args->Video[5]!=32||s->bytes/4/stride<height)return;
  unsigned scale=width>=1600?4:2;
  line(fb,stride,width,height,"X910 EL1 HANDOFF EXCEPTION",0,scale);
  hex(fb,stride,width,height,"ESR    ",esr,1,scale);
  hex(fb,stride,width,height,"ELR    ",elr,2,scale);
  hex(fb,stride,width,height,"FAR    ",far,3,scale);
  hex(fb,stride,width,height,"SPSR   ",spsr,4,scale);
  hex(fb,stride,width,height,"SCTLR  ",sctlr,5,scale);
  hex(fb,stride,width,height,"PHASE  ",s->phase,6,scale);
  fb[(height-1)*stride]=0x58454c31;fb[(height-1)*stride+1]=0x4641554c;
  __asm__ volatile("dsb sy":::"memory");
}
