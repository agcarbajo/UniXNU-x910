#!/usr/bin/env python3
"""Host test of DarwinBoot's kernel parser: old (UFS-DMA) vs new (arm64e) on real kernels.

Extracts the parser functions from both DarwinBoot.c files, compiles each into a tiny host program with EDK2-type
stubs, and prints status/base/end/entry/segments for every kernel given. Usage: run.py kernel...
"""
import re, subprocess, sys, tempfile
from pathlib import Path

W = Path('/Volumes/DATA/Proyectos/x910/iPad OS/artifacts')
SOURCES = {'old': W/'darwinboot-ufs-dma/DarwinBoot.c', 'new': W/'darwinboot-arm64e/DarwinBoot.c'}
PRELUDE = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
typedef uint8_t UINT8; typedef uint32_t UINT32; typedef uint64_t UINT64; typedef size_t UINTN;
typedef int BOOLEAN; typedef char CHAR8; typedef UINTN EFI_STATUS; typedef void VOID;
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define EFI_SUCCESS 0
#define EFI_UNSUPPORTED 3
#define EFI_LOAD_ERROR 1
#define EFI_ERROR(s) ((s)!=0)
#define EFI_PAGE_MASK 0xfffULL
#define SIZE_2MB 0x200000ULL
#define SIZE_256MB 0x10000000ULL
#define MAX_UINT64 UINT64_MAX
#define MIN(a,b) ((a)<(b)?(a):(b))
#define MAX(a,b) ((a)>(b)?(a):(b))
static UINT32 ReadUnaligned32(const UINT32*p){UINT32 v;memcpy(&v,p,4);return v;}
static UINT64 ReadUnaligned64(const UINT64*p){UINT64 v;memcpy(&v,p,8);return v;}
static void ZeroMem(void*p,UINTN n){memset(p,0,n);}
static int CompareMem(const void*a,const void*b,UINTN n){return memcmp(a,b,n);}
#define WINDOW_SIZE  SIZE_256MB
#define MAX_SEGMENTS 64
typedef struct { UINT64 Address, Size, FileOffset, FileSize; UINT32 Protection; } SEGMENT;
typedef struct { SEGMENT Segments[MAX_SEGMENTS]; UINTN Count; UINT64 Base, End, Entry; } KERNEL;
STATIC UINT32 U32 (CONST VOID *P) { return ReadUnaligned32 ((CONST UINT32 *)P); }
STATIC UINT64 U64 (CONST VOID *P) { return ReadUnaligned64 ((CONST UINT64 *)P); }
'''
MAIN = r'''
int main(int argc,char**argv){
  FILE*f=fopen(argv[1],"rb"); fseek(f,0,SEEK_END); long n=ftell(f); fseek(f,0,SEEK_SET);
  UINT8*d=malloc(n); fread(d,1,n,f); fclose(f);
  KERNEL k; EFI_STATUS s=ParseKernel(d,(UINTN)n,&k);
  printf("status=%zu base=%llx end=%llx entry=%llx count=%zu\n",s,(unsigned long long)k.Base,(unsigned long long)k.End,(unsigned long long)k.Entry,k.Count);
  if(!s) for(UINTN i=0;i<k.Count;i++) printf(" seg %llx %llx %llx %llx %x\n",(unsigned long long)k.Segments[i].Address,(unsigned long long)k.Segments[i].Size,(unsigned long long)k.Segments[i].FileOffset,(unsigned long long)k.Segments[i].FileSize,k.Segments[i].Protection);
  return 0;}
'''

def extract(text):
    start = text.index('STATIC\nEFI_STATUS\nParseKernel')
    if 'ParseKernelHeader (CONST' in text:
        start = text.index('STATIC\nEFI_STATUS\nParseKernelHeader')
    end = text.index('STATIC UINTN mUfsDmaOffset')
    return text[start:end]

work = Path(tempfile.mkdtemp())
bins = {}
for name, src in SOURCES.items():
    c = work/f'{name}.c'
    c.write_text(PRELUDE + extract(src.read_text()) + MAIN)
    exe = work/name
    subprocess.run(['/usr/bin/clang', '-O1', '-Wall', '-Wno-unused-function', '-fsanitize=address,undefined', str(c), '-o', str(exe)], check=True)
    bins[name] = exe
for kernel in sys.argv[1:]:
    res = {n: subprocess.run([str(b), kernel], capture_output=True, text=True, check=True).stdout for n, b in bins.items()}
    print('==', kernel)
    print(' old:', res['old'].splitlines()[0])
    print(' new:', res['new'].splitlines()[0])
    print(' identical' if res['old'] == res['new'] else ' DIFFERENT')
