// SPDX-License-Identifier: BSD-2-Clause-Patent
// Keep hardware confirmation consistent in the two existing menu systems.
#ifndef X910_NATIVE_MENU_KEYS_H
#define X910_NATIVE_MENU_KEYS_H
#ifndef SCAN_SUSPEND
#define SCAN_SUSPEND 0x0102
#endif
STATIC VOID
X910NormalizeConfirmKey (EFI_INPUT_KEY *Key)
{
  // Observed on SM-X910 ButtonsDxe: Power => scan=0x80, unicode=0.
  if (Key->ScanCode == 0x80 || Key->ScanCode == SCAN_SUSPEND || Key->ScanCode == SCAN_RIGHT) {
    Key->ScanCode = SCAN_NULL;
    Key->UnicodeChar = CHAR_CARRIAGE_RETURN;
  }
}
#endif
