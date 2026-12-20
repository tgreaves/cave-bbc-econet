#!/usr/bin/env python3
"""
Compare a jsbeeb capture of the original (capture_jsbeeb.mjs) with a run of
the web version's model (run_model.cjs) made with the same key.

  compare.py ORIGINAL MODEL

Reports:
  - the VDU output: how much of it matches, and for each screen mode
    change, how far the model's times drift from the original's after
    lining up the start (file loading times differ: see NET in intro.js)
  - the SOUND calls: whether they are the same calls in the same order
  - the screens: whether every screen the model settles on (for 2 cs or
    more) is one the original showed, byte for byte
"""
import difflib
import json
import sys

FRAME = 0x5000


def load(prefix):
    with open(prefix + '.json') as f:
        log = json.load(f)
    with open(prefix + '.frames', 'rb') as f:
        data = f.read()
    log['screens'] = [(fr['t'], fr['mode'], data[i * FRAME:(i + 1) * FRAME]) for i, fr in enumerate(log['frames'])]
    return log


def vdu(original, model):
    a, b = original['vdu'], model['vdu']
    matcher = difflib.SequenceMatcher(None, [c for _, c in a], [c for _, c in b], autojunk=False)
    pairs = [(m.a + k, m.b + k) for m in matcher.get_matching_blocks() for k in range(m.size)]
    print('VDU bytes: original %d, model %d, the same %d' % (len(a), len(b), len(pairs)))
    # Lined up again after every pause of half a second or more (a file
    # loading, or waiting for a key), which the model times differently
    starts = [i for i in range(len(a) - 1) if a[i][1] == 22 and a[i + 1][1] in (2, 7)] + [len(a)]
    for s, e in zip(starts, starts[1:]):
        stage = [(i, j) for i, j in pairs if s <= i < e]
        if len(stage) < 20:
            continue
        worst, anchor, previous = 0.0, stage[0], stage[0]
        for i, j in stage:
            if a[i][0] - a[previous[0]][0] >= 0.5 or b[j][0] - b[previous[1]][0] >= 0.5:
                anchor = (i, j)
            d = (b[j][0] - b[anchor[1]][0]) - (a[i][0] - a[anchor[0]][0])
            worst = max(worst, d, key=abs)
            previous = (i, j)
        span = a[stage[-1][0]][0] - a[stage[0][0]][0]
        print('  MODE %d at %6.2fs: %4d bytes over %5.2fs, largest drift %+.3fs' % (a[s + 1][1], a[s][0], len(stage), span, worst))
    return b[pairs[-1][1]][0]


def sounds(original, model):
    a = [(c & 3, amp, p & 0xFF, d & 0xFF) for _, c, amp, p, d in original['sounds']]
    b = [(c, amp, p, d) for _, c, amp, p, d, _, _ in model['sounds']]
    print('SOUND calls: original %d, model %d, %s' % (len(a), len(b), 'the same' if a == b[:len(a)] else 'DIFFERENT'))


def screens(original, model, until):
    for mode, lo, hi in ((2, 0, 20480), (7, 0x4C00, 0x4C00 + 1000)):
        seen = {s[lo:hi] for _, m, s in original['screens'] if m == mode}
        shown = [s for s in model['screens'] if s[0] <= until]
        settled = [(t, s[lo:hi]) for (t, m, s), (t2, _, _) in zip(shown, shown[1:]) if m == mode and t2 - t >= 0.02]
        missing = [t for t, s in settled if s not in seen]
        print('MODE %d screens the model settles on: %d, not shown by the original: %d%s'
              % (mode, len(settled), len(missing), ' (at %s)' % ', '.join('%.2fs' % t for t in missing[:8]) if missing else ''))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    original, model = load(sys.argv[1]), load(sys.argv[2])
    until = vdu(original, model)     # the model's time where the original's capture ends
    sounds(original, model)
    screens(original, model, until)
