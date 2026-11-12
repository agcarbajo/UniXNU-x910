#!/usr/bin/env python3
"""Reboot the X910 through the helper's rescue listener (TCP 7911, helper of 2026-11-11 and later): it runs on its own thread and
only reboots, so it answers when the main remote (7910) is stuck in a command. The tablet then returns to TWRP through the loader's
misc message. Usage: x910_rescue.py HOST"""
import os, socket, sys
token = open(os.path.expanduser('~/x910-work/remote-token')).read().strip()
c = socket.create_connection((sys.argv[1], 7911), timeout=10)
c.sendall((token + '\nreboot\n').encode())
c.settimeout(10)
try: print(c.recv(64).decode(errors='replace').strip())
except Exception as e: print('no answer:', e)
