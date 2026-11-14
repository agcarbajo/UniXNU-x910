#!/usr/bin/env python3
"""Copy and instrument the reviewed XNU IOUserClient unit; never edit input.

Fail closed on unexpected source shape. The compile database is optional;
when provided build only the copied translation unit to a separate object.
"""
import argparse
import difflib
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess

FUNCTIONS = (
    ('is_io_service_open_extended', 1, 'connect_type', 6),
    ('is_io_connect_method', 2, 'selector', 4),
)

def one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('source shape mismatch: ' + old[:70])
    return text.replace(old, new, 1)

def instrument(source, header, dispatch_metadata=True, protocol_status=False):
    source = one(source, 'extern "C" void proc_selfname(char * buf, int size);',
                 'extern "C" void proc_selfname(char * buf, int size);\n#include "' + str(header) + '"')
    # Only the reviewed synchronous fixed-output path is measured this round.
    # var-output and async are NOT claimed as covered.
    for name, operation, argument, expected in FUNCTIONS[:2]:
        match = re.search(r'\n' + re.escape(name) + r'\s*\(', source)
        if match is None:
            raise ValueError('function not found: ' + name)
        start = match.start()
        brace = source.index('\n{', start)
        end = source.index('\n}', brace) + 2
        body = source[brace:end]
        body = body[:2] + f'\n\tX910IOTrace trace({operation}, {argument});' + body[2:]
        returns = re.findall(r'^\s*return[ \t]+([^;\n]+);', body, re.M)
        if len(returns) != expected:
            raise ValueError(f'{name}: expected {expected} returns, found {len(returns)}')
        body = re.sub(r'^(\s*)return[ \t]+([^;\n]+);', r'\1return trace.finish(\2);', body, flags=re.M)
        # CHECK's hidden early return must also be observed; retain same cast.
        cls, obj, local = ('IOService', '_service', 'service') if operation == 1 else ('IOUserClient', 'connection', 'client')
        body = one(body, f'CHECK( {cls}, {obj}, {local} );',
                   f'{cls} * {local};\n\tif (!({local} = OSDynamicCast({cls}, {obj}))) {{\n\t\treturn trace.finish(kIOReturnBadArgument);\n\t}}')
        if operation == 1:
            body = one(body, '\tif (!owningTask)',
                '\ttrace.phase(strcmp(service->getMetaClass()->getClassName(), "com_apple_driver_FairPlayIOKit") == 0 ? 10 : 11);\n\tif (!owningTask)')
            body = one(body, '\t\tres = service->newUserClient(', '\t\ttrace.phase(2);\n\t\tres = service->newUserClient(')
            body = one(body, '\t\tif (propertiesDict) {', '\t\ttrace.status(3, res);\n\t\tif (propertiesDict) {')
            body = one(body, 'return trace.finish(err);', 'return trace.finish(err, res);')
        else:
            body = one(body, '\tio_filter_policy_t filterPolicy', '\ttrace.phase(4);\n\tio_filter_policy_t filterPolicy')
            body = one(body, '\t\tret = client->callExternalMethod(', '\t\ttrace.phase(5);\n\t\tret = client->callExternalMethod(')
            body = one(body, '\t\tret = client->callExternalMethod( selector, &args );',
                '\t\ttrace.shape(6, (uint32_t)args.structureOutputSize, (uint32_t)args.structureOutputDescriptorSize);\n\t\tret = client->callExternalMethod( selector, &args );\n\t\ttrace.shape(7, (uint32_t)args.structureOutputSize, (uint32_t)args.structureOutputDescriptorSize);')
        if operation == 2 and protocol_status:
            body = one(body, '\t\ttrace.phase(5);',
                '\t\ttrace.phase(5);\n\t\tconst bool x910_expected = selector == 21 && !strcmp(client->getMetaClass()->getClassName(), "com_apple_driver_FairPlayIOKitUserClient");\n\t\tconst uint32_t x910_object_size = x910_expected ? client->getMetaClass()->getClassSize() : 0;\n\t\ttrace.protocol_context(5, client, x910_object_size, x910_expected);')
            body = one(body, '\t\ttrace.shape(7, (uint32_t)args.structureOutputSize, (uint32_t)args.structureOutputDescriptorSize);',
                '\t\ttrace.shape(7, (uint32_t)args.structureOutputSize, (uint32_t)args.structureOutputDescriptorSize);\n\t\ttrace.protocol_status(ret, args.structureOutput, (uint32_t)args.structureOutputSize, args.structureOutputDescriptor == nullptr, x910_expected);\n\t\ttrace.protocol_context(9, client, x910_object_size, x910_expected);')
        source = source[:brace] + body + source[end:]
    if dispatch_metadata:
        source = one(source, '\tipcEnter(defaultLocking ? (defaultLockingSingleThreadExternalMethod ? kIPCLockWrite : kIPCLockRead) : kIPCLockNone);',
                     '\tx910_dispatch_target(this, selector, uc2022);\n\tipcEnter(defaultLocking ? (defaultLockingSingleThreadExternalMethod ? kIPCLockWrite : kIPCLockRead) : kIPCLockNone);')
    return source


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--compile-db', type=Path)
    p.add_argument("--no-dispatch-metadata", action="store_true")
    p.add_argument("--protocol-status", action="store_true")
    a = p.parse_args()
    if a.out.exists():
        raise SystemExit('output must be new; preserve previous experiments')
    a.out.mkdir(parents=True)
    header = Path(__file__).resolve().parents[1] / 'diagnostics/iokit-observer/observer.h'
    shutil.copy2(a.source, a.out / 'IOUserClient.before.cpp')
    shutil.copy2(header, a.out / 'observer.h')
    before = a.source.read_text()
    after = instrument(before, a.out.resolve() / 'observer.h', not a.no_dispatch_metadata, a.protocol_status)
    candidate = a.out.resolve() / 'IOUserClient.cpp'
    candidate.write_text(after)
    (a.out / 'observer.patch').write_text(''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='a/iokit/Kernel/IOUserClient.cpp', tofile='b/iokit/Kernel/IOUserClient.cpp')))
    report = {'input_sha256': hashlib.sha256(a.source.read_bytes()).hexdigest(),
              'input_modified': False, 'tablet_contacted': False,
              'coverage': ['open_extended', 'sync_fixed_output'], 'compile_rc': None}
    if a.compile_db:
        db = json.JSONDecoder().raw_decode(a.compile_db.read_text())[0]
        if Path(db['file']).resolve() != a.source.resolve():
            raise SystemExit('compile database does not match source')
        argv = [str(candidate) if x == db['file'] else x for x in db['arguments']]
        # A copied unit still needs the original adjacent private headers.
        argv.extend(['-iquote', str(a.source.resolve().parent)])
        argv[argv.index('-o') + 1] = str(a.out.resolve() / 'IOUserClient.cpo')
        (a.out / 'compile-command.json').write_text(json.dumps(argv, indent=2))
        with (a.out / 'compile.log').open('w') as log:
            run = subprocess.run(argv, cwd=db['directory'], stdout=log, stderr=subprocess.STDOUT)
        report['compile_rc'] = run.returncode
    assert report['input_sha256'] == hashlib.sha256(a.source.read_bytes()).hexdigest()
    (a.out / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report))
    if report['compile_rc']:
        raise SystemExit(report['compile_rc'])

if __name__ == '__main__':
    main()
