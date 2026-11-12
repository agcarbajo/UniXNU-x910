#!/usr/bin/env python3
"""Use a source partition driver without implicit GPT repair during discovery."""
from pathlib import Path

def apply(repo):
    platform = repo / 'Platforms/Samsung/gts9uPkg'
    binary = 'Binaries/dm2q/MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf'
    source = 'MdeModulePkg/Universal/Disk/PartitionDxe/PartitionDxe.inf'
    for name in ['DXE.inc', 'APRIORI.inc']:
        path = platform / 'Include' / name
        text = path.read_text()
        if binary not in text and source not in text:
            raise RuntimeError(f'partition include not found: {path}')
        path.write_text(text.replace(binary, source))
    path = repo / 'Mu_Basecore/MdeModulePkg/Universal/Disk/PartitionDxe/Gpt.c'
    text = path.read_text()
    if 'X910: discover GPT without automatic media writes' in text:
        return
    start = text.index('  //\n  // Check primary and backup partition tables\n')
    end = text.index('  DEBUG ((DEBUG_INFO, " Valid primary and Valid backup partition table', start)
    text = text[:start] + '''  // X910: discover GPT without automatic media writes. The raw LUN remains
  // exportable for an explicit host repair even if both headers are invalid.
  if (!PartitionValidGptTable (BlockIo, DiskIo, PRIMARY_PART_HEADER_LBA, PrimaryHeader)) {
    if (!PartitionValidGptTable (BlockIo, DiskIo, LastBlock, BackupHeader)) {
      DEBUG ((DEBUG_ERROR, "X910 GPT: neither copy validates; raw LUN only\\n"));
      goto Done;
    }
    CopyMem (PrimaryHeader, BackupHeader, sizeof (*PrimaryHeader));
    DEBUG ((DEBUG_WARN, "X910 GPT: reading valid backup in RAM; primary not repaired\\n"));
  } else if (!PartitionValidGptTable (BlockIo, DiskIo, LastBlock, BackupHeader)) {
    DEBUG ((DEBUG_WARN, "X910 GPT: reading valid primary; backup not repaired\\n"));
  }

''' + text[end:]
    text = text.replace(' Valid primary and Valid backup partition table\\n', ' X910 GPT: at least one valid copy selected\\n')
    signature = 'BOOLEAN\nPartitionRestoreGptTable ('
    # There is a forward declaration with the same name near the file start.
    opening = text.index('{', text.rindex(signature))
    depth = 1; end = opening + 1
    while depth:
        if text[end] == '{': depth += 1
        elif text[end] == '}': depth -= 1
        end += 1
    text = text[:opening] + '''{
  (VOID)BlockIo;
  (VOID)DiskIo;
  (VOID)PartHeader;
  DEBUG ((DEBUG_WARN, "X910 GPT: automatic repair is disabled\\n"));
  return FALSE;
}''' + text[end:]
    path.write_text(text)

if __name__ == '__main__':
    apply(Path('/home/agcar/unixnu-gts9u-20261022'))
    print('Source GPT discovery enabled; automatic GPT repair disabled')
