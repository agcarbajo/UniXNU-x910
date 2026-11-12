"""Syntax-only check of the patched copies with the resolved tree's saved compile commands (no object written)."""
import json,subprocess,sys,pathlib
S=pathlib.Path(__file__).resolve().parent
T=pathlib.Path.home()/'x910-build/27/UniXNU-ipados27/out/x910/ipados-27.0.1-24A446/x910_ipados27_minimal/tree'
def run(cmdfile,src,orig):
    c=json.load(open(cmdfile));out=[];skip=False
    for i,a in enumerate(c):
        if skip:skip=False;continue
        if a==orig:out.append(str(src));continue
        if a=='-o':skip=True;continue
        out.append(a)
    out=[a for a in out if a!='-c'];out.append('-fsyntax-only')
    # find cwd from the recipe used by build-arm-driver (record directory): use tree root
    r=subprocess.run(out,cwd=str(T/'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT'),capture_output=True,text=True)
    print(src.name,'rc',r.returncode);print((r.stdout+r.stderr)[-3000:])
run(T/'build/native-legacy-display/compile-command.json',S/'syntax/GopFramebuffer/NativeLegacyDisplay.cpp',str(T/'drivers/GopFramebuffer/NativeLegacyDisplay.cpp'))
for name in ('NativeAdrenoSubmit.cpp','NativeAdrenoPublish.cpp'):
    run(T/'build/adreno740/compile-command.json',S/'syntax/Adreno740'/name,str(T/'drivers/Adreno740/NativeAdrenoService.cpp'))
# GpuPowerProbe (board): the Adreno740 flags plus the include directories build-x910-legacy-display-27.py gives it
c=json.load(open(T/'build/adreno740/compile-command.json'));out=[];skip=False
for a in c:
    if skip:skip=False;continue
    if a==str(T/'drivers/Adreno740/NativeAdrenoService.cpp'):out.append(str(S/'syntax/x910/GpuPowerProbe.cpp'));continue
    if a=='-o':skip=True;continue
    if a=='-c':continue
    out.append(a)
for d in ('drivers/Adreno740','kits/ArmSmmu4K','kits/AdrenoFirmware','kits/AdrenoPM4','kits/Sm8550Platform','kits/x910'):out+=['-I',str(T/d)]
out.append('-fsyntax-only')
r=subprocess.run(out,cwd=str(T/'build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/iokit/DEVELOPMENT'),capture_output=True,text=True)
print('GpuPowerProbe.cpp rc',r.returncode);print([l for l in (r.stdout+r.stderr).splitlines() if 'error' in l][:20])
