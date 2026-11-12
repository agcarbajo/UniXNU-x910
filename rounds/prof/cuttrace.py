#!/usr/bin/env python3
"""The records of a frame trace written after an earlier copy of it (the file only grows): OUT = FULL past EARLIER's length, on the
72-byte record grid. Usage: cuttrace.py EARLIER FULL OUT"""
import os, sys
n = os.path.getsize(sys.argv[1]) // 72 * 72
data = open(sys.argv[2], 'rb').read()
open(sys.argv[3], 'wb').write(data[n:])
print('kept', (len(data) - n) // 72, 'records of', len(data) // 72)
