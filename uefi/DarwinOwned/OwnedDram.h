// SPDX-License-Identifier: BSD-2-Clause-Patent
// Opt-in ADT binding to the exact allocation owned by DarwinBoot, not all RAM.
#ifndef DARWIN_OWNED_DRAM_H
#define DARWIN_OWNED_DRAM_H

typedef struct {
  UINTN Base;
  UINTN Size;
} DARWIN_OWNED_DRAM;

STATIC BOOLEAN
DarwinOwnedDramNode (CONST UINT8 *Data, UINTN Size, UINTN *Offset, UINTN Depth,
                    UINTN Parent, DARWIN_OWNED_DRAM *Result)
{
  UINT32 Props, Children, Length;
  UINTN Index, Path, Base, Bytes, Marker, NameLength;
  CONST UINT8 *Name;
  CONST CHAR8 *Key;
  if ((Depth > 64) || (*Offset > Size) || (Size - *Offset < 8)) { return FALSE; }
  Props = ReadUnaligned32 ((CONST UINT32 *)(Data + *Offset));
  Children = ReadUnaligned32 ((CONST UINT32 *)(Data + *Offset + 4));
  *Offset += 8;
  if (Props > (Size - *Offset) / 36) { return FALSE; }
  Base = Bytes = Marker = MAX_UINTN;
  Name = NULL; NameLength = 0;
  for (Index = 0; Index < Props; Index++) {
    if ((Size - *Offset < 36) || (ScanMem8 (Data + *Offset, 32, 0) == NULL)) { return FALSE; }
    Key = (CONST CHAR8 *)(Data + *Offset);
    Length = ReadUnaligned32 ((CONST UINT32 *)(Data + *Offset + 32));
    *Offset += 36;
    if ((Length > Size - *Offset) || (ALIGN_VALUE ((UINTN)Length, 4) > Size - *Offset)) { return FALSE; }
    if (AsciiStrCmp (Key, "name") == 0) {
      if (Name != NULL) { return FALSE; }
      Name = Data + *Offset; NameLength = Length;
    }
    if (AsciiStrCmp (Key, "dram-base") == 0) {
      if ((Base != MAX_UINTN) || (Length != 8)) { return FALSE; }
      Base = *Offset;
    }
    if (AsciiStrCmp (Key, "dram-size") == 0) {
      if ((Bytes != MAX_UINTN) || (Length != 8)) { return FALSE; }
      Bytes = *Offset;
    }
    if (AsciiStrCmp (Key, "darwinboot-owned-dram") == 0) {
      if ((Marker != MAX_UINTN) || (Length != 8)) { return FALSE; }
      Marker = *Offset;
    }
    *Offset += ALIGN_VALUE ((UINTN)Length, 4);
  }
  Path = 3;
  if (Depth == 0) { Path = 0; }
  if ((Depth == 1) && (Parent == 0) && (NameLength == 7) &&
      (CompareMem (Name, "chosen", 7) == 0)) { Path = 1; }
  if (Marker != MAX_UINTN) {
    if ((Path != 1) || (Result->Base != MAX_UINTN) ||
        (Base == MAX_UINTN) || (Bytes == MAX_UINTN) ||
        (ReadUnaligned64 ((CONST UINT64 *)(Data + Marker)) != 1) ||
        (ReadUnaligned64 ((CONST UINT64 *)(Data + Base)) != 0) ||
        (ReadUnaligned64 ((CONST UINT64 *)(Data + Bytes)) != 0)) { return FALSE; }
    Result->Base = Base; Result->Size = Bytes;
  }
  if (Children > (Size - *Offset) / 8) { return FALSE; }
  for (Index = 0; Index < Children; Index++) {
    if (!DarwinOwnedDramNode (Data, Size, Offset, Depth + 1, Path, Result)) { return FALSE; }
  }
  return TRUE;
}

STATIC BOOLEAN
DarwinBindOwnedDram (UINT8 *Data, UINTN Size, UINT64 Base, UINT64 Bytes, BOOLEAN *Bound)
{
  UINTN Offset;
  DARWIN_OWNED_DRAM Fields;
  if (Bound == NULL) { return FALSE; }
  *Bound = FALSE;
  if ((Data == NULL) || (Base == 0) || (Bytes == 0) || (Base > MAX_UINT64 - Bytes)) { return FALSE; }
  Fields.Base = Fields.Size = MAX_UINTN;
  Offset = 0;
  if (!DarwinOwnedDramNode (Data, Size, &Offset, 0, 3, &Fields) || (Offset != Size)) { return FALSE; }
  if (Fields.Base != MAX_UINTN) {
    WriteUnaligned64 ((UINT64 *)(Data + Fields.Base), Base);
    WriteUnaligned64 ((UINT64 *)(Data + Fields.Size), Bytes);
    *Bound = TRUE;
  }
  return TRUE;
}
#endif
