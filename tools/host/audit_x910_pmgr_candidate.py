"""Finish the deferred PMGR reference audit against the actual linked candidate."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'sources/UniXNU/kits/NativePrelink'))
from native_prelink import macho, backed_offset, exports


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--candidate', type=Path, required=True)
    p.add_argument('--ci-artifact', type=Path, required=True)
    a = p.parse_args()
    candidate = a.candidate.resolve()
    report_path = a.ci_artifact / 'component-reports/sheng-platform-power/build-report.json'
    report = json.loads(report_path.read_text())
    data = candidate.read_bytes()
    meta = macho(data)
    # The final linker may internalize weak inline guard methods. Inspect all
    # defined symbols, including those locals, rather than only public exports.
    names = {p[2]: int(p[0], 16) for line in subprocess.check_output(
        ['llvm-nm-22', '--defined-only', candidate], text=True).splitlines()
        if len(p := line.split()) == 3}
    entries = report['vtable_entries']
    assert len(entries) == 340 and all(entries), 'Exact provider vtable required'

    def ptr(va):
        return struct.unpack_from('<Q', data, backed_offset(meta['segments'], va, 8, len(data)))[0]

    vtable = names['__ZTV18ShengPlatformPower'] + 16
    bindings = {n: int(va, 16) for n, va in report['bindings'].items()}
    for slot, name in enumerate(entries):
        actual = ptr(vtable + slot * 8)
        if slot in (0, 1, 7) or 168 <= slot < 340 and slot not in (320, 321):
            assert '18ShengPlatformPower' in name and actual == names[name], (slot, name)
        elif slot in (320, 321):
            assert '9ApplePMGR' in name
            assert actual == bindings[name] == ptr(0xfffffff005ce26d8 + slot * 8)
        else:
            assert actual == names[name] == ptr(names['__ZTV6IOPMGR'] + 16 + slot * 8), (slot, name)
    for name, va in bindings.items():
        assert names[name] == va, ('Original binding differs', name)
    for symbol in ('_sheng_pmgr_run', '_sheng_pmgr_checkpoint', '_sheng_pmgr_observation'):
        assert symbol in names, symbol
    source = ROOT / 'sources/UniXNU-sheng/package/ShengPlatformPower.cpp'
    assert hashlib.sha256(source.read_bytes()).hexdigest() == report['source_sha256']

    # Run the complete upstream AMFI/PMGR/target-provider instruction audit.
    upstream = ROOT / 'sources/UniXNU/scripts/audit-amfi-pmgr-contract.py'
    script = upstream.read_text()
    old = "(ROOT / '.cache/firmware/kernelcache.macho/kernelcache.release.ipad7.decompressed').read_bytes()"
    original = ROOT / 'artifacts/xnu-ipados17-inputs/ipsw/21H461/kernelcache.decompressed'
    assert script.count(old) == 1
    script = script.replace(old, 'Path(' + repr(str(original)) + ').read_bytes()')
    script = script.replace("ROOT / 'build/amfi-pmgr-contract/report.json'", 'Path(' + repr(str(candidate.parent / 'pmgr-original-contract.json')) + ')')
    saved = sys.argv
    try:
        sys.argv = [str(upstream), '--candidate', str(candidate)]
        exec(compile(script, str(upstream), 'exec'), {'__file__': str(upstream), '__name__': '__main__'})
    finally:
        sys.argv = saved
    result = dict(passed=True, kernel_sha256=hashlib.sha256(data).hexdigest(),
                  checked_provider_slots=340, original_bindings=bindings,
                  source_sha256=report['source_sha256'], runtime_qualified=False,
                  functional_power_backend=False)
    (candidate.parent / 'pmgr-abi-audit.json').write_text(json.dumps(result, indent=2) + '\n')
    print('PASS: all 340 final linked provider slots and original PMGR/AMFI contracts')


if __name__ == '__main__':
    main()
