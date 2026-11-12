"""Run actual serial write/mirroring code against an instrumented framebuffer."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
REPO=Path('/home/agcar/unixnu-gts9u-20261022')

def function(text,name):
    start=text.index(name+' (')
    start=text.rfind('\n',0,start)+1
    # Include return type and optional EFIAPI/STATIC preceding function name.
    while start>0:
        previous=text.rfind('\n',0,start-1)+1
        line=text[previous:start].strip()
        if line not in ['STATIC','VOID','UINTN','EFIAPI']:break
        start=previous
    pos=text.index('{',start);depth=1;end=pos+1
    while depth:
        if text[end]=='{':depth+=1
        elif text[end]=='}':depth-=1
        end+=1
    return text[start:end]+'\n'

class FrameBufferUiTests(unittest.TestCase):
    def test_real_serial_sink_with_ui_owner(self):
        serial=(REPO/'Silicon/Silicium/SiliciumPkg/Library/FrameBufferSerialPortLib/FrameBufferSerialPortLib.c').read_text()
        actual=function(serial,'MirrorToPersistentLog')+function(serial,'SerialPortWrite')
        fixture=(ROOT/'tests/framebuffer_ui.c').read_text().replace('// INSERT_ACTUAL_SERIAL_FUNCTIONS',actual)
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder);(base/'tests').mkdir();(base/'firmware').mkdir()
            header=re.sub(r'^#include[^\n]*\n','',(ROOT/'firmware/FrameBufferUiControl.h').read_text(),flags=re.M)
            (base/'firmware/FrameBufferUiControl.h').write_text(header)
            (base/'tests/frame.c').write_text(fixture)
            subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-fsanitize=address,undefined',
                            str(base/'tests/frame.c'),'-o',str(base/'frame')],check=True)
            subprocess.run([str(base/'frame')],check=True,timeout=15)

if __name__=='__main__':unittest.main()
