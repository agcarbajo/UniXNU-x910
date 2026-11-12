"""Compile actual BDS/storage policy headers against deterministic UEFI mocks."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]

class BootPolicyTests(unittest.TestCase):
    def compile_and_run(self, fixture, header):
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            (base/'tests').mkdir();(base/'firmware').mkdir()
            (base/'tests'/fixture).write_text((ROOT/'tests'/fixture).read_text())
            text=(ROOT/'firmware'/header).read_text()
            text=re.sub(r'^#include[^\n]*\n','',text,flags=re.M)
            (base/'firmware'/header).write_text(text)
            exe=base/'policy'
            subprocess.run(['cc','-std=c11','-fshort-wchar','-Wall','-Wextra','-Werror',
                            '-fsanitize=address,undefined',str(base/'tests'/fixture),'-o',str(exe)],check=True)
            subprocess.run([str(exe)],check=True,timeout=15)

    def test_normal_boot_and_manual_maintenance(self):
        self.compile_and_run('normal_boot_policy.c','NormalBoot.h')

    def test_storage_only_bindings(self):
        self.compile_and_run('storage_connect.c','UfsStorageConnect.h')

    def test_native_confirmation_keys(self):
        self.compile_and_run('native_keys.c','NativeMenuKeys.h')

    def test_native_boot_sequence(self):
        prefix=(ROOT/'tests/normal_boot_policy.c').read_text().split('#include "../firmware/NormalBoot.h"')[0]
        prefix+='''
typedef uint32_t UINT32;
static UINTN StrSize(const CHAR16 *s) { UINTN n=0;while(s[n])n++;return (n+1)*sizeof(*s); }
static EFI_STATUS EfiBootManagerGetBootManagerMenu(EFI_BOOT_MANAGER_LOAD_OPTION *);
static VOID EfiBootManagerFreeLoadOption(EFI_BOOT_MANAGER_LOAD_OPTION *);
static BOOLEAN X910SetFrameBufferUiOwner(BOOLEAN);
'''
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)
            native=re.sub(r'^#include[^\n]*\n','',(ROOT/'firmware/NativeBoot.h').read_text(),flags=re.M)
            source=prefix+native+(ROOT/'tests/native_boot_cases.c').read_text()
            (p/'native.c').write_text(source)
            subprocess.run(['cc','-std=c11','-fshort-wchar','-Wall','-Wextra','-Werror',
                            '-fsanitize=address,undefined',str(p/'native.c'),'-o',str(p/'native')],check=True)
            subprocess.run([str(p/'native')],check=True,timeout=15)

if __name__=='__main__':unittest.main()
