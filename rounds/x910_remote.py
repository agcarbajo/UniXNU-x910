#!/usr/bin/env python3
"""Remote control of the X910 helper over Wi-Fi (remote1): finds the tablet on the local /24 by its open TCP 7910 (or --host), sends the
token from ~/x910-work/remote-token (never printed), then each command; prints the replies. "cat <path>" saves the file with --out.
usage: x910_remote.py [--host IP] [--out FILE] CMD [CMD ...]       e.g.  x910_remote.py "alive backboardd" "bks"  /  --out f.txt "cat /path" """
import argparse, concurrent.futures, os, socket, sys
TOKEN = open(os.path.expanduser('~/x910-work/remote-token')).read().strip()
def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try: s.connect(('192.168.1.1', 9)); return s.getsockname()[0]
    finally: s.close()
def probe(ip):
    try:
        c = socket.create_connection((ip, 7910), timeout=0.4); c.close(); return ip
    except OSError: return None
def find():
    base = '.'.join(local_ip().split('.')[:3])
    with concurrent.futures.ThreadPoolExecutor(64) as ex:
        for ip in ex.map(probe, ['%s.%d' % (base, i) for i in range(1, 255)]):
            if ip: return ip
    return None
def readline(f):
    l = f.readline(); return l.decode(errors='replace') if l else ''
def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--host'); ap.add_argument('--out'); ap.add_argument('cmds', nargs='+')
    a = ap.parse_args()
    host = a.host or find()
    if not host: sys.exit('no tablet answering on TCP 7910')
    c = socket.create_connection((host, 7910), timeout=60); f = c.makefile('rb')
    c.sendall((TOKEN + '\n').encode()); hello = readline(f)
    print('host', host, '|', hello.strip()[:200])
    if not hello.startswith('X910 remote ready'): sys.exit(1)
    for cmd in a.cmds:
        c.sendall((cmd + '\n').encode())
        if cmd.startswith('cat '):
            head = readline(f)
            if head.startswith('OK '):
                n = int(head.split()[1]); data = f.read(n)
                if a.out: open(a.out, 'wb').write(data); print('saved', n, 'bytes to', a.out)
                else: sys.stdout.write(data.decode(errors='replace'))
            else: print(head.strip())
            continue
        while True:
            l = readline(f)
            if not l or l.strip() == 'END': break
            sys.stdout.write(l)
    c.sendall(b'quit\n'); c.close()
main()
