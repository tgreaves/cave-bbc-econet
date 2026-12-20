#!/usr/bin/env python3
"""
Build a DFS disc image (.ssd) of the original loading sequence, to run in a
BBC Micro emulator: !BOOT, BANNER, PRINT, CHEADER, SCENE, CAVEST, CAVM7,
MC, CHECK and CAVE, booting with *EXEC !BOOT.

The Econet files have no load addresses; these are the ones the programs
assume (BASIC at PAGE, SCENE at &3000).  With --stub-mc, MC is replaced by
a two-line program that sets ?&70=99 and waits, to mark the end of the
animation.

Usage: make_disc.py OUTPUT.ssd [--stub-mc]
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ORIGINAL = os.path.join(HERE, '..', '..', 'original', 'cave-plus', 'original')

BASIC = (0xFF1900, 0xFF8023)
_STUB_LINE = b' ?&70=99:\xf5 \xfd \xa3'                     # 10 ?&70=99:REPEAT UNTIL FALSE
STUB = bytes([0x0D, 0x00, 0x0A, 4 + len(_STUB_LINE)]) + _STUB_LINE + b'\x0d\xff'


def read(name):
    with open(os.path.join(ORIGINAL, name), 'rb') as f:
        return f.read()


def files(stub_mc):
    return [
        ('!BOOT', read('!BOOT'), 0, 0),
        ('BANNER', read('BANNER'), *BASIC),
        ('PRINT', read('PRINT'), 0, 0),
        ('CHEADER', read('CHEADER'), *BASIC),
        ('SCENE', read('SCENE'), 0x3000, 0x3000),
        ('CAVEST', read('CaveSt'), *BASIC),
        ('CAVM7', read('CavM7'), 0x7C00, 0x7C00),
        ('MC', STUB if stub_mc else read('MC'), *BASIC),
        ('CHECK', read('Check'), *BASIC),
        ('CAVE', read('Cave'), 0xFF1200, 0xFF8023),
    ]


def ssd(entries):
    sector0, sector1 = bytearray(256), bytearray(256)
    sector0[0:8] = b'CAVEPLUS'
    image = bytearray(800 * 256)
    sector = 2
    placed = []
    for name, data, load, execute in entries:
        placed.append((name, data, load, execute, sector))
        image[sector * 256:sector * 256 + len(data)] = data
        sector += (len(data) + 255) // 256
    for i, (name, data, load, execute, start) in enumerate(reversed(placed)):
        sector0[8 + i * 8:15 + i * 8] = name.encode().ljust(7)
        sector0[15 + i * 8] = ord('$')
        length = len(data)
        sector1[8 + i * 8:16 + i * 8] = bytes([
            load & 0xFF, load >> 8 & 0xFF, execute & 0xFF, execute >> 8 & 0xFF, length & 0xFF, length >> 8 & 0xFF,
            (execute >> 16 & 3) << 6 | (length >> 16 & 3) << 4 | (load >> 16 & 3) << 2 | (start >> 8 & 3),
            start & 0xFF])
    sector1[5] = len(entries) * 8
    sector1[6] = 3 << 4 | 800 >> 8          # boot option 3: *EXEC !BOOT
    sector1[7] = 800 & 0xFF
    image[0:256], image[256:512] = sector0, sector1
    return bytes(image[:sector * 256])


if __name__ == '__main__':
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], 'wb') as f:
        f.write(ssd(files('--stub-mc' in sys.argv)))
