"""Exercise the actual late-init staging helper on the real compiled C10 object."""
from pathlib import Path
import ast,hashlib,json,struct,subprocess,sys
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho
llvm=Path('/usr/bin')
def run(args):subprocess.run([str(x) for x in args],check=True)
def require(c,why):
    if not c:raise RuntimeError(why)
tree=ast.parse((ROOT/'ci-worktree/ci/build-x910-display-ci.py').read_text())
helper=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='stage_late')
exec(compile(ast.Module(body=[helper],type_ignores=[]),'<actual CI helper>','exec'))
source=ROOT/'artifacts/xnu-macos/ufs-rootC10-failed/q2q-xnu-source-43/display-objects/NativeLegacyDisplay.o'
out=ROOT/'artifacts/native-ram-block-diagnostic/c10-display';late=out/'NativeLegacyDisplay.late.o'
original=source.read_bytes();stage_late(source,late,'NativeLegacyDisplay')
def sections(b):return {s['name']:b[s['fileoff']:s['fileoff']+s['size']] for g in macho(b)['segments'] for s in g['sections']}
a=sections(original);b=sections(late.read_bytes())
require(a['__text']==b['__text'] and '__mod_init_func' in a and '__mod_init_func' not in b,'Instructions unchanged and init section removed')
failed=False
try:stage_late(source,out/'negative-wrong-name.o','WrongName')
except RuntimeError:failed=True
require(failed,'Wrong initializer name must be rejected')
require(source.read_bytes()==original,'Compiled original input preserved')
(out/'late-init-test.json').write_text(json.dumps(dict(passed=True,instructions_unchanged=True,wrong_name_rejected=True,
    input_sha256=hashlib.sha256(original).hexdigest(),late_sha256=hashlib.sha256(late.read_bytes()).hexdigest()),indent=2)+'\n')
print('PASS: actual compiled Mach-O staged, text unchanged, original input preserved, wrong initializer refused')
