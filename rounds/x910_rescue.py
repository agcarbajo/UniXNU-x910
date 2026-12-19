#!/usr/bin/env python3
"""Reboot the X910 through the helper's rescue listener (TCP 7911, helper of 2026-11-11 and later): it runs on its own thread and
only reboots, so it answers when the main remote (7910) is stuck in a command. The tablet then returns to TWRP through the loader's
misc message. Usage: x910_rescue.py HOST"""
from pathlib import Path
import socket
import sys


def main(host):
    token = (Path.home() / 'x910-work/remote-token').read_text().strip()
    try:
        with socket.create_connection((host, 7911), timeout=10) as connection:
            connection.sendall((token + '\nreboot\n').encode())
            with connection.makefile('rb') as reply:
                acknowledged = reply.readline(64) == b'REBOOTING\n'
    except OSError:
        acknowledged = False
    if not acknowledged:
        print('Recovery listener did not acknowledge the reboot.', file=sys.stderr)
        return 1
    print('REBOOTING')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 2:
        raise SystemExit('Usage: x910_rescue.py HOST')
    raise SystemExit(main(sys.argv[1]))
