"""Run tablet diagnostics through explicitly selected local ADB or an optional SSH relay.

All persistent outputs are written on this PC. The default transport is now local, as requested by the owner.
"""
import argparse
import base64
import gzip
import hashlib
import os
from pathlib import Path
import shutil
import subprocess

HOST = os.environ.get('X910_ADB_HOST', 'local')
SERIAL = __import__('os').environ['X910_ADB_SERIAL']


def adb_command(*arguments):
    """Use this PC by default; an explicit X910_ADB_HOST selects the relay."""
    if HOST == 'local':
        return ['adb', '-s', SERIAL, *arguments]
    return ['ssh', '-T', '-o', 'BatchMode=yes', HOST,
            f'adb -s {SERIAL} ' + ' '.join(arguments)]



def exec_out(*arguments, timeout=180):
    # Arguments here are internal ADB/dd arguments, never user-supplied shell.
    if any(any(c not in '/._-=abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' for c in a)
           for a in arguments):
        raise ValueError('Unsupported remote command argument')
    # Windows adb shell translates binary LF bytes; exec-out preserves bytes
    # but merges remote stderr. Suppress stderr inside this RAM wrapper.
    wrapper = '/tmp/x910-binary-read.sh'
    encoded = base64.b64encode(b'exec "$@" 2>/dev/null\n').decode()
    shell("set -eu\nprintf '%s' '"+encoded+"' | base64 -d > "+wrapper+'\n')
    return subprocess.run(adb_command('exec-out','sh',wrapper,*arguments),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          check=True, timeout=timeout).stdout


def stage_gzip(source, destination, folder):
    """Stream a compressed local file through MSI directly into tablet RAM."""
    if not destination.startswith('/tmp/x910-') or any(c not in '/._-abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' for c in destination):
        raise ValueError('Staging is restricted to an explicit tablet RAM path')
    source = Path(source)
    packed = Path(folder)/(source.name+'.gz')
    with source.open('rb') as src, gzip.open(packed, 'wb', compresslevel=1) as dst:
        shutil.copyfileobj(src, dst, 1048576)
    receiver = '/tmp/x910-gzip-receive.sh'
    # Windows adb shell's stdin is not binary-clean for all deflate bytes.
    # ASCII armour the compressed stream; the tablet verifies the final hash.
    armoured = packed.with_suffix(packed.suffix+'.b64')
    armoured.write_bytes(base64.b64encode(packed.read_bytes()))
    script = ('set -eu\nbase64 -d | gzip -d > '+destination+'\n').encode()
    encoded = base64.b64encode(script).decode()
    shell("set -eu\nprintf '%s' '"+encoded+"' | base64 -d > "+receiver+'\n')
    with armoured.open('rb') as stream:
        result = subprocess.run(adb_command('shell','-T','sh',receiver),
                       stdin=stream, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       check=False, timeout=240)
    if result.returncode:
        raise RuntimeError('RAM transfer failed: '+result.stdout.decode(errors='replace')+result.stderr.decode(errors='replace'))
    expected = hashlib.sha256(source.read_bytes()).hexdigest()
    actual = shell('sha256sum '+destination).split()[0]
    if actual != expected:
        raise RuntimeError('Tablet RAM staging hash mismatch')
    return expected


def stage_gzip_chunks(source, destination, folder, chunk_bytes=4*1024*1024):
    """Stage a large image in bounded ASCII transfers, verifying each append."""
    if not destination.startswith('/tmp/x910-') or any(c not in '/._-abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' for c in destination):
        raise ValueError('Explicit tablet RAM path required')
    if not 1048576 <= chunk_bytes <= 8*1048576: raise ValueError('Invalid chunk size')
    source=Path(source);packed=Path(folder)/(source.name+'.gz')
    with source.open('rb') as src,gzip.open(packed,'wb',compresslevel=1) as dst:
        shutil.copyfileobj(src,dst,1048576)
    remote_packed=destination+'.gz';chunk_path=destination+'.chunk'
    receiver=destination+'.receive.sh'
    shell(f'set -eu\n: > {remote_packed}\n')
    total=packed.stat().st_size;offset=0
    with packed.open('rb') as stream:
        while chunk:=stream.read(chunk_bytes):
            digest=hashlib.sha256(chunk).hexdigest()
            script=(f'set -eu\nbase64 -d > {chunk_path}\n'
                    f'test "$(sha256sum {chunk_path} | cut -d \' \' -f 1)" = {digest}\n'
                    f'test "$(stat -c %s {remote_packed})" = {offset}\n'
                    f'cat {chunk_path} >> {remote_packed}\n'
                    f'test "$(stat -c %s {remote_packed})" = {offset+len(chunk)}\n')
            encoded=base64.b64encode(script.encode()).decode()
            shell("set -eu\nprintf '%s' '"+encoded+"' | base64 -d > "+receiver+'\n')
            result=subprocess.run(adb_command('shell','-T','sh',receiver),input=base64.b64encode(chunk),
                capture_output=True,timeout=180)
            if result.returncode:raise RuntimeError('Chunk staging failed: '+result.stdout.decode(errors='replace')+result.stderr.decode(errors='replace'))
            offset+=len(chunk)
            print(f'RAM image transfer: {offset}/{total} compressed bytes verified',flush=True)
    shell(f'set -eu\ngzip -d -c {remote_packed} > {destination}\n')
    expected=hashlib.sha256(source.read_bytes()).hexdigest()
    if shell('sha256sum '+destination).split()[0]!=expected:raise RuntimeError('Final RAM image hash mismatch')
    shell(f'rm {remote_packed} {chunk_path} {receiver}\n')
    return expected


def shell(script, timeout=180):
    result = subprocess.run(
        adb_command('shell','-T','sh'),
        input=script.replace('\r\n', '\n').encode(),
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=timeout,
        check=False)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors='replace') + result.stderr.decode(errors='replace'))
    return result.stdout.decode(errors='replace')


def read(path, output):
    if any(c not in '/._-@~abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789' for c in path):
        raise ValueError('Only simple absolute tablet paths are accepted')
    if not path.startswith('/'):
        raise ValueError('An absolute tablet path is required')
    with Path(output).open('wb') as stream:
        subprocess.run(adb_command('exec-out','cat',path),
                       stdout=stream, check=True, timeout=240)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--script', type=Path)
    parser.add_argument('--read')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    if args.script:
        print(shell(args.script.read_text(encoding='utf-8')), end='')
    elif args.read and args.out:
        read(args.read, args.out)
    else:
        parser.error('Use --script, or --read with --out')
