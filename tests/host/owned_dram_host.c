#include <stdint.h>
#include <stddef.h>
#include <string.h>
typedef uint8_t UINT8;
typedef uint32_t UINT32;
typedef uint64_t UINT64;
typedef size_t UINTN;
typedef char CHAR8;
typedef int BOOLEAN;
#define STATIC static
#define CONST const
#define TRUE 1
#define FALSE 0
#define MAX_UINTN SIZE_MAX
#define MAX_UINT64 UINT64_MAX
#define ALIGN_VALUE(n,a) (((n)+(a)-1)&~((a)-1))
#define ScanMem8(p,n,v) memchr(p,v,n)
#define AsciiStrCmp strcmp
#define CompareMem memcmp
static UINT32 ReadUnaligned32(const UINT32 *p) { UINT32 n;memcpy(&n,p,4);return n; }
static UINT64 ReadUnaligned64(const UINT64 *p) { UINT64 n;memcpy(&n,p,8);return n; }
static void WriteUnaligned64(UINT64 *p,UINT64 n) { memcpy(p,&n,8); }
#include "../firmware/DarwinOwned/OwnedDram.h"
int bind_owned(UINT8 *p,UINTN size,UINT64 base,UINT64 bytes,int *bound) {
  BOOLEAN did=FALSE;
  int result=DarwinBindOwnedDram(p,size,base,bytes,&did);
  *bound=did;
  return result;
}
