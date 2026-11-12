// SPDX-License-Identifier: BSD-2-Clause-Patent
// Reserved log-header bit shared by all independently linked serial libraries.
#ifndef X910_FRAME_BUFFER_UI_CONTROL_H
#define X910_FRAME_BUFFER_UI_CONTROL_H
#include <Library/BaseLib.h>
#include <Library/BaseMemoryLib.h>
#include <Library/CacheMaintenanceLib.h>
#include <Library/FrameBufferSerialLog.h>
#include <Library/PcdLib.h>

#define X910_FRAME_BUFFER_UI_OWNED 1U

STATIC inline FRAME_BUFFER_SERIAL_LOG *
X910FrameBufferLog (VOID)
{
  UINTN Base = (UINTN)FixedPcdGet64 (PcdFrameBufferSerialLogBase);
  UINTN Size = (UINTN)FixedPcdGet32 (PcdFrameBufferSerialLogSize);
  FRAME_BUFFER_SERIAL_LOG *Log;
  if (Base == 0 || Size <= sizeof (*Log)) { return NULL; }
  Log = (FRAME_BUFFER_SERIAL_LOG *)Base;
  if (Log->Signature != FRAME_BUFFER_SERIAL_LOG_SIGNATURE ||
      Log->Version != FRAME_BUFFER_SERIAL_LOG_VERSION ||
      Log->Capacity != Size - sizeof (*Log)) { return NULL; }
  return Log;
}

STATIC inline BOOLEAN
X910FrameBufferUiOwned (VOID)
{
  FRAME_BUFFER_SERIAL_LOG *Log = X910FrameBufferLog ();
  return Log != NULL && (((volatile FRAME_BUFFER_SERIAL_LOG *)Log)->Reserved & X910_FRAME_BUFFER_UI_OWNED) != 0;
}

STATIC inline BOOLEAN
X910SetFrameBufferUiOwner (BOOLEAN Owned)
{
  UINTN Base = (UINTN)FixedPcdGet64 (PcdFrameBufferSerialLogBase);
  UINTN Size = (UINTN)FixedPcdGet32 (PcdFrameBufferSerialLogSize);
  FRAME_BUFFER_SERIAL_LOG *Log;
  BOOLEAN Previous;
  if (Base == 0 || Size <= sizeof (*Log)) { return FALSE; }
  Log = X910FrameBufferLog ();
  if (Log == NULL) {
    Log = (FRAME_BUFFER_SERIAL_LOG *)Base;
    ZeroMem (Log, Size);
    Log->Version = FRAME_BUFFER_SERIAL_LOG_VERSION;
    Log->Capacity = (UINT32)(Size - sizeof (*Log));
    MemoryFence ();
    Log->Signature = FRAME_BUFFER_SERIAL_LOG_SIGNATURE;
  }
  Previous = X910FrameBufferUiOwned ();
  if (Owned) { ((volatile FRAME_BUFFER_SERIAL_LOG *)Log)->Reserved |= X910_FRAME_BUFFER_UI_OWNED; }
  else { ((volatile FRAME_BUFFER_SERIAL_LOG *)Log)->Reserved &= ~X910_FRAME_BUFFER_UI_OWNED; }
  MemoryFence ();
  WriteBackDataCacheRange (Log, sizeof (*Log));
  return Previous;
}
#endif
