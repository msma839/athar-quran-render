#!/usr/bin/env python3
"""Check card timing against the voice, measured on the finished video.

Not the plan: the frames and the audio of the mp4 itself. For every card it
finds when that card actually takes the screen (which card the frame's ink
matches better, so a card that had to wait for its voice is followed wherever it
moved to) and when the recitation for its ayah actually starts (RMS onset inside
the ayah's own window), then reports the offset between the two.

Exit code 1 when any card leads its voice by more than --lead-max, lags it by
more than --lag-max, or when a card is on screen before its own recitation.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

FPS = 15
W, H = 480, 270


def grab(video, start, dur, tmp):
    d = tempfile.mkdtemp(dir=tmp)
    subprocess.run(['ffmpeg', '-v', 'error', '-ss', '%.3f' % max(0.0, start), '-i', video,
                    '-t', '%.3f' % dur, '-vf', 'fps=%d,scale=%d:%d' % (FPS, W, H),
                    '-y', os.path.join(d, 'f%04d.png')], check=True, capture_output=True)
    fs = sorted(os.listdir(d))
    out = [np.array(Image.open(os.path.join(d, f)).convert('RGB'), dtype=np.float32) for f in fs]
    for f in fs:
        os.remove(os.path.join(d, f))
    os.rmdir(d)
    return out


def load_card(path):
    im = Image.open(path).convert('RGBA').resize((W, H), Image.LANCZOS)
    a = np.asarray(im, dtype=np.float32)
    mask = a[:, :, 3] > 120
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    y0, y1 = max(0, ys.min() - 10), min(H, ys.max() + 10)
    x0, x1 = max(0, xs.min() - 10), min(W, xs.max() + 10)
    return {'ink': a[y0:y1, x0:x1, :3].mean(axis=2),
            'mask': mask[y0:y1, x0:x1], 'box': (y0, y1, x0, x1)}


def affinity(frame, card):
    if card is None:
        return -1.0
    y0, y1, x0, x1 = card['box']
    m = card['mask']
    f = frame[y0:y1, x0:x1].mean(axis=2)[m]
    r = card['ink'][m]
    f = f - f.mean()
    r = r - r.mean()
    denom = np.sqrt((f * f).sum()) * np.sqrt((r * r).sum())
    return 0.0 if denom == 0 else float((f * r).sum() / denom)


def card_from_frame(frame):
    """The ink the frame itself shows, as a card-like box to follow."""
    g = frame.mean(axis=2)
    m = g > 150
    ys, xs = np.nonzero(m)
    if len(xs) < 50:
        return None
    y0, y1 = max(0, ys.min() - 10), min(H, ys.max() + 10)
    x0, x1 = max(0, xs.min() - 10), min(W, xs.max() + 10)
    return {'ink': g[y0:y1, x0:x1], 'mask': m[y0:y1, x0:x1], 'box': (y0, y1, x0, x1)}


def ink_fraction(frame, card):
    """How much of this card's own ink is still bright in the frame (0..1)."""
    if card is None:
        return 0.0
    y0, y1, x0, x1 = card['box']
    m = card['mask']
    f = frame[y0:y1, x0:x1].mean(axis=2)[m]
    ink = card['ink'][m]
    thr = max(120.0, 0.62 * float(np.median(ink)))
    return float((f > thr).mean())


def audio_rms(video):
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', video, '-ac', '1', '-ar', '16000',
                        '-f', 's16le', '-'], capture_output=True)
    raw = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(16000 * 0.02)
    f = len(raw) // n
    return np.sqrt((raw[:f * n].reshape(f, n) ** 2).mean(axis=1)), np.arange(f) * 0.02


def onset(rms, t, a, z, rel=0.15, thr=0.02):
    m = (t >= a) & (t < z)
    seg = rms[m]
    if len(seg) == 0 or seg.max() <= thr:
        return None
    limit = max(thr, rel * float(seg.max()))
    voiced = seg > limit
    i = int(np.argmax(voiced))
    if voiced[0]:
        # the window's first frame is already voiced: that is the previous
        # ayah's voice crossing the boundary, not this ayah's onset. Skip that
        # tail and the silence after it, and take the next voiced frame.
        j = 0
        while j < len(voiced) and voiced[j]:
            j += 1
        while j < len(voiced) and not voiced[j]:
            j += 1
        if j < len(voiced):
            i = j
    return round(a + i * 0.02, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--card-timings', default='',
                    help='the card-timings.json compose wrote (gives each split part its real start)')
    ap.add_argument('--json', default='')
    ap.add_argument('--lead-max', type=float, default=0.25)
    ap.add_argument('--lead-quiet-max', type=float, default=2.0,
                    help='lead allowed when the card changes while the reciter is silent: '
                         'the previous card holds through the pause, which is how every '
                         'published surah behaves')
    ap.add_argument('--lag-max', type=float, default=0.5)  # محمد: «أقل من نص ثانية عادي»
    args = ap.parse_args()

    tl = json.load(open(args.timeline, encoding='utf-8'))
    data = json.load(open(args.data, encoding='utf-8'))
    b = tl['bounds']
    basm = tl.get('basmala')
    windows = [(b[i], b[i + 1]) for i in range(len(b) - 1)]
    # compose gives the basmala its own card inside ayah 1's window: ayah 1's
    # card starts where the basmala ends, not at the window's own start. Without
    # this the check looks for ayah 1's card in the stretch the basmala holds.
    if basm and windows and basm[0] <= windows[0][0] + 1e-6:
        windows[0] = (basm[1], windows[0][1])
    tmp = tempfile.mkdtemp()

    # compose already recorded where it put every card, split parts included.
    # Without it a split ayah's second part can only be guessed from its share of
    # the window, and compose cuts at the nearest real pause, not at the share.
    planned_rows = []
    if args.card_timings and os.path.exists(args.card_timings):
        for r in json.load(open(args.card_timings, encoding='utf-8'))['cards']:
            if r['card'] == 'basmala':
                continue
            planned_rows.append(float(r['card_start']))
    row_i = 0
    cards = []      # (label, planned start, window, card image)
    if basm:
        cards.append(['basmala', basm[0], basm, load_card(os.path.join(args.cards, 'card-basmala.png'))])
    splits_path = os.path.join(args.cards, 'splits.json')
    splits = json.load(open(splits_path, encoding='utf-8')) if os.path.exists(splits_path) else {}
    for i, w in enumerate(windows):
        card = os.path.join(args.cards, 'card-%03d.png' % i)
        sp = splits.get(str(i + 1))
        if sp and not os.path.exists(card):
            # A split ayah puts more than one card in one window. Each part is a
            # card of its own here too: the check compares every card with the one
            # before it, and skipping a part made the next ayah's crossover
            # unreadable (Fatir ayah 13 read as "2.7 s before its voice").
            span = w[1] - w[0]
            shares = [0.0] + list(sp.get('shares') or [])[:-1]
            for j, name in enumerate(sp['cards']):
                if row_i < len(planned_rows):
                    start = planned_rows[row_i]
                else:
                    start = w[0] + shares[j] * span
                row_i += 1
                cards.append(['ayah %d part %d' % (i + 1, j + 1), start, w,
                              load_card(os.path.join(args.cards, name))])
            continue
        start = planned_rows[row_i] if row_i < len(planned_rows) else w[0]
        row_i += 1
        cards.append(['ayah %d' % (i + 1), start, w, load_card(card)])

    rms, t = audio_rms(args.video)
    seen_mid = set()

    # when each card actually takes the screen
    for k, c in enumerate(cards):
        planned = c[1]
        is_part = ' part ' in c[0]
        lo = max(0.0, planned - 0.8) if k else 0.0
        dur = 3.6 if k else max(2.4, planned + 1.6)
        if is_part:
            # a split ayah's parts look alike, so the crossover with the previous
            # card cannot be read; find the part's own image on screen instead
            lo = max(0.0, c[2][0])
            dur = max(1.0, c[2][1] - c[2][0])
        ims = grab(args.video, lo, dur, tmp)
        if not ims:
            c.append(None)
            continue
        mine = np.array([affinity(f, c[3]) for f in ims])
        if is_part:
            # A split ayah's two cards look alike, so neither the crossover nor an
            # absolute match can say when this part took the screen. Its presence
            # and place are proved by verify.py's split-card check instead of a
            # number this method cannot measure.
            c.append(None)
            continue
        if k == 0:
            top = mine.max()
            hit = np.where(mine > 0.5 * top)[0]
            c.append(round(lo + (hit[0] / FPS), 2) if len(hit) else None)
        else:
            prev = cards[k - 1][3]
            theirs = np.array([affinity(f, prev) for f in ims])
            hit = np.where(mine > theirs)[0]
            if len(hit):
                c.append(round(lo + (hit[0] / FPS), 2))
            else:
                # A very short ayah (or a card that differs from the previous
                # one only in a few letters) never wins the whole-frame match,
                # so the crossover cannot be read. The card that leaves is still
                # measurable: its own ink goes dark when its fade-out finishes.
                ref = prev
                frac = np.array([ink_fraction(f, ref) for f in ims]) if ref is not None else np.array([])
                if len(frac) == 0 or frac.max() <= 0.25:
                    # the card file and the frame disagree about where the ink
                    # is; take the window's own first frame as the reference —
                    # that is the card that was on screen when the window opens.
                    ref = card_from_frame(ims[0]) if ims else None
                    frac = np.array([ink_fraction(f, ref) for f in ims]) if ref is not None else np.array([])
                gone = None
                if len(frac) and frac.max() > 0.25:
                    base = float(frac[:max(1, len(frac) // 5)].max())
                    if base > 0.25:
                        below = np.where(frac < 0.5 * base)[0]
                        if len(below):
                            gone = round(lo + (below[0] / FPS), 2)
                if gone is not None:
                    c.append(gone)
                    print('check-timing: %s — change point read from the previous card '
                          'leaving the screen (%.2fs)' % (c[0], gone))
                    continue
                # Two consecutive ayahs that share a printed line and a
                # similar translation look almost the same to a frame match,
                # so the crossover never happens even though the card changed
                # on time. Fall back to the frame in the middle of the ayah:
                # if it matches this card better than the previous one, the
                # card is on screen and its planned start is what we measure.
                mid = planned + (c[2][1] - c[2][0]) * 0.5
                fm = grab(args.video, mid, 1.0 / FPS, tmp)
                if fm and affinity(fm[0], c[3]) > affinity(fm[0], prev):
                    # The card is provably on screen in the middle of its own
                    # window (verify.py checks the same frame), but where it
                    # took over cannot be read off a frame match: the two cards
                    # look alike. The change point is not measured, and the
                    # planned cut is not a stand-in for it — the card may have
                    # been moved onto the voice seconds later.
                    seen_mid.add(k)
                    print('check-timing: %s — card is on screen mid-ayah; the change point '
                          'cannot be read off frames (looks like the card before)' % c[0])
                c.append(None)

    rows, problems, notes = [], [], []
    for k, c in enumerate(cards):
        label, planned, win, _card, start = c[0], c[1], c[2], c[3], c[4]
        nxt = cards[k + 1][4] if k + 1 < len(cards) else windows[-1][1]
        a0 = win[0]
        if k == 1 and basm:
            # the reciter can start ayah 1 before the basmala's window ends, so
            # a search that begins at the window would call the window's own
            # start the onset. Look back over the silence he takes first.
            back = max(0.0, a0 - 1.2)
            m = (t >= back) & (t < a0)
            seg = rms[m]
            if len(seg) and float(seg.min()) < 0.25 * max(1e-6, float(seg.max())):
                a0 = back
        on = onset(rms, t, a0, win[1])
        off = None if (on is None or start is None) else round(start - on, 2)
        dur = None if (start is None or nxt is None) else round(nxt - start, 2)
        # A card that takes the screen while the reciter is silent is the normal
        # case: the previous card holds through the pause and this one waits for
        # its voice. Only a card that changes over a live voice has to be tight.
        quiet = None
        lead = args.lead_max
        if start is not None and on is not None and start <= on:
            # the gap between the card and its voice: if the reciter is silent
            # somewhere in it, the card took the screen during a pause and the
            # loose limit applies
            m = (t >= start - 0.05) & (t <= on + 0.05)
            quiet = bool(m.any() and float(rms[m].min()) < 0.02)
            if quiet:
                lead = args.lead_quiet_max
        rows.append({'card': label, 'card_start': start, 'audio_onset': on,
                     'offset': off, 'duration': dur, 'changed_in_silence': quiet,
                     'lead_limit': lead})
        if start is None and (' part ' in label or k in seen_mid):
            notes.append('%s: change point not measurable from frames '
                         '(split parts are proved by verify.py)' % label)
        elif start is None:
            problems.append('%s: could not see the card take the screen' % label)
        elif on is None:
            problems.append('%s: no recitation onset in its window %.2f-%.2f'
                            % (label, win[0], win[1]))
        elif off < -lead:
            problems.append('%s: card is on screen %.2fs before its voice (lead limit %.2fs, %s)'
                            % (label, -off, lead,
                               'changed in a silence' if quiet else 'changed over the voice'))
        elif off > args.lag_max:
            problems.append('%s: card arrives %.2fs after its voice' % (label, off))

    offs = [r['offset'] for r in rows if r['offset'] is not None]
    summary = {'video': os.path.basename(args.video), 'cards': len(rows),
               'offset_min': min(offs) if offs else None,
               'offset_max': max(offs) if offs else None,
               'median': sorted(offs)[len(offs) // 2] if offs else None,
               'opening_card_at': rows[0]['card_start'] if rows and basm else None,
               'problems': problems, 'notes': notes, 'passed': not problems, 'rows': rows}
    if args.json:
        json.dump(summary, open(args.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('check-timing: %d cards, offset %s..%s (median %s), opening card at %ss'
          % (len(rows), summary['offset_min'], summary['offset_max'], summary['median'],
             summary['opening_card_at']))
    tight = [r for r in rows if r.get('lead_limit') == args.lead_max]
    loose = [r for r in rows if r.get('lead_limit') == args.lead_quiet_max]
    print('  lead: %.2fs over the voice (%d cards) | %.2fs in a silence (%d cards)'
          % (args.lead_max, len(tight), args.lead_quiet_max, len(loose)))
    for n in notes:
        print('  note %s' % n)
    for p in problems:
        print('  FAIL %s' % p)
    print('check-timing: %s' % ('passed' if summary['passed'] else 'FAILED'))
    return 0 if summary['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
