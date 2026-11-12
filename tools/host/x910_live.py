"""Local orchestration for the Ubuntu recovery session via MSI's SSH jump."""
import argparse
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT/'artifacts/ubuntu-repair-20261024'


def command(remote):
    return ['ssh', '-T', '-J', 'agcar@msi-arturo', '-o', 'BatchMode=yes',
            '-o', 'StrictHostKeyChecking=yes', '-o',
            'UserKnownHostsFile="'+(FOLDER/'known_hosts').as_posix()+'"',
            '-i', str(Path.home()/'.ssh/id_ed25519'),
            'agcar@172.16.42.1', remote]


def maintenance_credential():
    # Reuse the existing local Ubuntu maintenance credential without logging
    # or persisting its value in a new file or in the SSH command line.
    existing = subprocess.run(['wsl', '-d', 'Ubuntu-24.04', '-u', 'root',
                               '--exec', 'cat', '/root/tabsudo.sh'],
                              capture_output=True, check=True).stdout.decode()
    match = re.search(r'^export SSHPASS=(.+)$', existing, re.M)
    if not match:
        raise RuntimeError('Existing local maintenance credential unavailable')
    return match.group(1).strip().encode()


def run(script, root=False, timeout=180):
    if root:
        data = maintenance_credential()+b'\n'+script.encode()
        remote = "sudo -S -p '' sh -s"
    else:
        data = script.encode()
        remote = 'sh -s'
    result = subprocess.run(command(remote), input=data, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=timeout)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors='replace'))
    return result.stdout.decode(errors='replace')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path)
    parser.add_argument('--root', action='store_true')
    parser.add_argument('--out', type=Path)
    args = parser.parse_args()
    output = run(args.script.read_text(encoding='utf-8'), args.root)
    if args.out:
        args.out.write_text(output, encoding='utf-8')
    else:
        print(output, end='')
