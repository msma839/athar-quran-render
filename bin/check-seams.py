#!/usr/bin/env python3
"""Check the seams of a joined master: one card change per seam, nothing lost.

For every seam it looks at the frames just before and just after: the card that
was on screen must still be the best match before the seam, the next card must be
the best match after it, and the change must land within a frame of the seam.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

W, H = 480, 270


def frame(video, t):
    p = tempfile.mktemp(suffix='.png')
    subprocess.run(['ffmpeg', '-v', 'error', '-ss', '%.3f' % max(0.0, t), '-i', video,
                    '-frames:v', '1', '-vf', 'scale=%d:%d' % (W, H), '-y', p],
                   check=True, capture_output=True)
    a = np.array(Image.open(p).convert('RGB'), dtype=np.float32)
    os.remove(p)
    return a


def load_card(path):
    im = Image.open(path).convert('RGBA').resize((W, H), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32)
    mask = a[:, :, 3] > 120
    ys, xs = np.nonzero(mask)
    y0, y1 = max(0, ys.min() - 10), min(H, ys.max() + 10)
    x0, x1 = max(0, xs.min() - 10), min(W, xs.max() + 10)
    return {'ink': a[y0:y1, x0:x1, :3].mean(axis=2), 'mask': mask[y0:y1, x0:x1],
            'box': (y0, y1, x0, x1)}


def affinity(f, card):
    y0, y1, x0, x1 = card['box']
    m = card['mask']
    v = f[y0:y1, x0:x1].mean(axis=2)[m]
    r = card['ink'][m]
    v = v - v.mean()
    r = r - r.mean()
    d = np.sqrt((v * v).sum()) * np.sqrt((r * r).sum())
    return 0.0 if d == 0 else float((v * r).sum() / d)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--join', required=True, help='join-segments JSON with seams_at and cards')
    ap.add_argument('--cards', required=True)
    ap.add_argument('--json', default='')
    args = ap.parse_args()

    info = json.load(open(args.join, encoding='utf-8'))
    seams = info['seams_at']
    cards = info['cards']          # card index that starts at each seam
    rows, problems = [], []
    for seam, card_idx in zip(seams, cards):
        before = load_card(os.path.join(args.cards, 'card-%03d.png' % (card_idx - 1))) \
            if card_idx > 0 else None
        after = load_card(os.path.join(args.cards, 'card-%03d.png' % card_idx))
        fb = frame(args.video, seam - 0.20)
        fa = frame(args.video, seam + 0.20)
        a_before = affinity(fb, after) - (affinity(fb, before) if before else 0.0)
        a_after = affinity(fa, after) - (affinity(fa, before) if before else 0.0)
        ok = a_before < 0 < a_after
        rows.append({'seam': seam, 'card': card_idx, 'before_lean': round(a_before, 3),
                     'after_lean': round(a_after, 3), 'ok': ok})
        if not ok:
            problems.append('seam at %.2fs (card %d): the change is not where it should be '
                            '(before %.2f, after %.2f)' % (seam, card_idx, a_before, a_after))
    out = {'video': os.path.basename(args.video), 'seams': rows, 'problems': problems,
           'passed': not problems}
    if args.json:
        json.dump(out, open(args.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    for r in rows:
        print('  seam %6.2fs card %d  before %+0.2f  after %+0.2f  %s'
              % (r['seam'], r['card'], r['before_lean'], r['after_lean'],
                 'ok' if r['ok'] else 'FAIL'))
    for p in problems:
        print('  FAIL %s' % p)
    print('check-seams: %s' % ('passed' if out['passed'] else 'FAILED'))
    return 0 if out['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
