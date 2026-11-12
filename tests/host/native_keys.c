#include <assert.h>
#include <stdint.h>
#include <stdio.h>
typedef void VOID;
typedef struct {uint16_t ScanCode,UnicodeChar;} EFI_INPUT_KEY;
#define STATIC static
#define SCAN_NULL 0
#define SCAN_UP 1
#define SCAN_DOWN 2
#define SCAN_RIGHT 3
#define CHAR_CARRIAGE_RETURN 13
#include "../firmware/NativeMenuKeys.h"
int main(void) {
 EFI_INPUT_KEY key;
 for(unsigned i=0;i<0x200;i++) {
  key=(EFI_INPUT_KEY){i,0};X910NormalizeConfirmKey(&key);
  if(i==0x80 || i==SCAN_SUSPEND || i==SCAN_RIGHT)assert(key.ScanCode==SCAN_NULL && key.UnicodeChar==13);
  else assert(key.ScanCode==i && key.UnicodeChar==0);
 }
 key=(EFI_INPUT_KEY){0,13};X910NormalizeConfirmKey(&key);assert(key.UnicodeChar==13);
 key=(EFI_INPUT_KEY){SCAN_UP,0};X910NormalizeConfirmKey(&key);assert(key.ScanCode==SCAN_UP);
 key=(EFI_INPUT_KEY){SCAN_DOWN,0};X910NormalizeConfirmKey(&key);assert(key.ScanCode==SCAN_DOWN);
 puts("PASS: observed Power 0x80 and Suspend/Right become Enter; volume/navigation/unknown keys unchanged");
 return 0;
}
