#!/usr/bin/env python3
"""
List a tokenised BBC BASIC II program as text.

Unlike BBCBasicToText.py, it leaves strings, REM and DATA alone, so the
teletext codes inside them stay codes instead of turning into keywords
(the old tool showed CHR$131, yellow, as "MOD").  Bytes that aren't
printable ASCII are shown in braces: teletext control codes by name,
{yellow}, {double}, and anything else as hex, {&FF}, with runs folded,
{&FF*27}.  Text stored with bit 7 set, which teletext ignores, is shown as
the text it is.

Usage: list_basic.py PROGRAM [OUTPUT]
"""

import sys

TOKENS = {
    0x80: 'AND', 0x81: 'DIV', 0x82: 'EOR', 0x83: 'MOD', 0x84: 'OR', 0x85: 'ERROR', 0x86: 'LINE', 0x87: 'OFF',
    0x88: 'STEP', 0x89: 'SPC', 0x8A: 'TAB(', 0x8B: 'ELSE', 0x8C: 'THEN', 0x8E: 'OPENIN', 0x8F: 'PTR',
    0x90: 'PAGE', 0x91: 'TIME', 0x92: 'LOMEM', 0x93: 'HIMEM', 0x94: 'ABS', 0x95: 'ACS', 0x96: 'ADVAL', 0x97: 'ASC',
    0x98: 'ASN', 0x99: 'ATN', 0x9A: 'BGET', 0x9B: 'COS', 0x9C: 'COUNT', 0x9D: 'DEG', 0x9E: 'ERL', 0x9F: 'ERR',
    0xA0: 'EVAL', 0xA1: 'EXP', 0xA2: 'EXT', 0xA3: 'FALSE', 0xA4: 'FN', 0xA5: 'GET', 0xA6: 'INKEY', 0xA7: 'INSTR(',
    0xA8: 'INT', 0xA9: 'LEN', 0xAA: 'LN', 0xAB: 'LOG', 0xAC: 'NOT', 0xAD: 'OPENUP', 0xAE: 'OPENOUT', 0xAF: 'PI',
    0xB0: 'POINT(', 0xB1: 'POS', 0xB2: 'RAD', 0xB3: 'RND', 0xB4: 'SGN', 0xB5: 'SIN', 0xB6: 'SQR', 0xB7: 'TAN',
    0xB8: 'TO', 0xB9: 'TRUE', 0xBA: 'USR', 0xBB: 'VAL', 0xBC: 'VPOS', 0xBD: 'CHR$', 0xBE: 'GET$', 0xBF: 'INKEY$',
    0xC0: 'LEFT$(', 0xC1: 'MID$(', 0xC2: 'RIGHT$(', 0xC3: 'STR$', 0xC4: 'STRING$(', 0xC5: 'EOF', 0xC6: 'AUTO',
    0xC7: 'DELETE', 0xC8: 'LOAD', 0xC9: 'LIST', 0xCA: 'NEW', 0xCB: 'OLD', 0xCC: 'RENUMBER', 0xCD: 'SAVE',
    0xCF: 'PTR', 0xD0: 'PAGE', 0xD1: 'TIME', 0xD2: 'LOMEM', 0xD3: 'HIMEM', 0xD4: 'SOUND', 0xD5: 'BPUT',
    0xD6: 'CALL', 0xD7: 'CHAIN', 0xD8: 'CLEAR', 0xD9: 'CLOSE', 0xDA: 'CLG', 0xDB: 'CLS', 0xDC: 'DATA', 0xDD: 'DEF',
    0xDE: 'DIM', 0xDF: 'DRAW', 0xE0: 'END', 0xE1: 'ENDPROC', 0xE2: 'ENVELOPE', 0xE3: 'FOR', 0xE4: 'GOSUB',
    0xE5: 'GOTO', 0xE6: 'GCOL', 0xE7: 'IF', 0xE8: 'INPUT', 0xE9: 'LET', 0xEA: 'LOCAL', 0xEB: 'MODE', 0xEC: 'MOVE',
    0xED: 'NEXT', 0xEE: 'ON', 0xEF: 'VDU', 0xF0: 'PLOT', 0xF1: 'PRINT', 0xF2: 'PROC', 0xF3: 'READ', 0xF4: 'REM',
    0xF5: 'REPEAT', 0xF6: 'REPORT', 0xF7: 'RESTORE', 0xF8: 'RETURN', 0xF9: 'RUN', 0xFA: 'STOP', 0xFB: 'COLOUR',
    0xFC: 'TRACE', 0xFD: 'UNTIL', 0xFE: 'WIDTH', 0xFF: 'OSCLI',
}

# Teletext control codes, as MODE 7 shows them
TELETEXT = {
    0x81: 'red', 0x82: 'green', 0x83: 'yellow', 0x84: 'blue', 0x85: 'magenta', 0x86: 'cyan', 0x87: 'white',
    0x88: 'flash', 0x89: 'steady', 0x8C: 'normal', 0x8D: 'double',
    0x91: 'gfx red', 0x92: 'gfx green', 0x93: 'gfx yellow', 0x94: 'gfx blue', 0x95: 'gfx magenta',
    0x96: 'gfx cyan', 0x97: 'gfx white', 0x98: 'conceal', 0x99: 'contiguous', 0x9A: 'separated',
    0x9C: 'black bg', 0x9D: 'new bg', 0x9E: 'hold', 0x9F: 'release',
}

TOKEN_LINE, TOKEN_REM, TOKEN_DATA = 0x8D, 0xF4, 0xDC


def literal(data):
    """Printable ASCII as it is, everything else in braces, runs folded.

    Teletext ignores bit 7, so after a text colour (or at the start) a byte
    with it set shows as the character the screen shows; after a graphics
    colour it is a mosaic and stays in hex.
    """
    out = []
    graphics = False
    i = 0
    while i < len(data):
        c = data[i]
        if 0x81 <= c <= 0x87:
            graphics = False
        elif 0x91 <= c <= 0x97:
            graphics = True
        if 0x20 <= c < 0x7F or (not graphics and 0xA0 <= c < 0xFF):
            out.append(chr(c & 0x7F))
            i += 1
            continue
        run = 1
        while i + run < len(data) and data[i + run] == c:
            run += 1
        name = TELETEXT.get(c, '&%02X' % c)
        out.append('{%s%s}' % (name, '*%d' % run if run > 1 else ''))
        i += run
    return ''.join(out)


def line_number(b1, b2, b3):
    lo = b2 ^ ((b1 << 2) & 0xC0)
    hi = b3 ^ ((b1 << 4) & 0xC0)
    return hi * 256 + lo


def detokenise(body):
    out = []
    i = 0
    while i < len(body):
        c = body[i]
        if c == 0x22:                        # a string, to its closing quote
            j = body.find(b'"', i + 1)
            j = len(body) if j < 0 else j
            out.append('"' + literal(body[i + 1:j]) + ('"' if j < len(body) else ''))
            i = j + 1
        elif c in (TOKEN_REM, TOKEN_DATA):   # the rest of the line is text
            out.append(TOKENS[c] + literal(body[i + 1:]))
            break
        elif c == TOKEN_LINE and i + 3 < len(body) + 1:
            out.append(str(line_number(*body[i + 1:i + 4])))
            i += 4
        elif c in TOKENS:
            out.append(TOKENS[c])
            i += 1
        else:
            out.append(literal(bytes([c])))
            i += 1
    return ''.join(out)


def listing(data):
    lines = []
    i = 0
    while i + 3 < len(data) and data[i] == 0x0D and data[i + 1] != 0xFF:
        number = data[i + 1] * 256 + data[i + 2]
        length = data[i + 3]
        lines.append('%5d%s' % (number, detokenise(data[i + 4:i + length])))
        i += length
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3):
        sys.exit(__doc__)
    with open(sys.argv[1], 'rb') as f:
        text = listing(f.read())
    if len(sys.argv) == 3:
        with open(sys.argv[2], 'w') as f:
            f.write(text)
    else:
        sys.stdout.write(text)
