#!/usr/bin/env python3
"""Split an ayah that is too tall for one card across two frames.

The renderer draws one card per ayah and cuts on the timeline's bounds. Rather
than teach compose a second kind of entry, this rewrites the render's own inputs:
the long ayah becomes two consecutive entries (same ayah number, the printed
lines divided between them, the translation divided with them), and the timeline
gets one more bound — placed on a real pause inside that ayah, never estimated.

  python3 bin/split-ayahs.py --data work/data.json --timeline work/timeline.json \
      --splits work/cards/splits.json --data-out work/data2.json \
      --timeline-out work/timeline2.json --audio work/audio.wav
"""
import argparse
import json
import subprocess
import sys

import numpy as np


def sentence_cut(words, share):
    """Cut the translation at a sentence end near the text's share, not mid-sentence."""
    n = len(words)
    if n < 2:
        return max(1, n)
    target = share * n
    best = None
    for i, w in enumerate(words):
        if i + 1 < n and w.rstrip() and w.rstrip()[-1] in '.?!;:':
            d = abs((i + 1) - target)
            if best is None or d < best[0]:
                best = (d, i + 1)
    if best and best[0] <= max(2.0, 0.18 * n):
        return best[1]
    return max(1, min(n - 1, int(round(target))))


def pauses(path, hop_ms=20, sr=16000, rel=0.06, min_sil=0.20):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
                          '-f', 's16le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = int(sr * hop_ms / 1000)
    n = len(x) // hop
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    thr = max(0.008, rel * float(rms.max()))
    out, start = [], None
    for i, v in enumerate(rms > thr):
        if not v and start is None:
            start = i
        elif v and start is not None:
            out.append((start * hop_ms / 1000.0, i * hop_ms / 1000.0))
            start = None
    return [(s, e) for s, e in out if e - s >= min_sil]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--splits', required=True)
    ap.add_argument('--data-out', required=True)
    ap.add_argument('--timeline-out', required=True)
    ap.add_argument('--audio', required=True)
    a = ap.parse_args()

    data = json.load(open(a.data, encoding='utf-8'))
    tl = json.load(open(a.timeline, encoding='utf-8'))
    splits = json.load(open(a.splits, encoding='utf-8'))
    bounds = list(tl['bounds'])
    P = pauses(a.audio)

    ayahs = []
    new_bounds = [bounds[0]]
    for i, entry in enumerate(data['ayahs']):
        start, end = bounds[i], bounds[i + 1]
        sp = splits.get(str(entry['ayah']))
        if not sp or len(entry['fragments']) < 2:
            ayahs.append(entry)
            new_bounds.append(end)
            continue
        share = sp['shares'][0]
        frags = entry['fragments']
        k = max(1, min(len(frags) - 1, int(round(share * len(frags)))))
        words = entry['translation'].split()
        cut = sentence_cut(words, share)
        # the cut must sit in a real pause inside the ayah's own window
        target = start + share * (end - start)
        inside = [p for p in P if start + 0.4 < (p[0] + p[1]) / 2 < end - 0.4]
        if not inside:
            print('split-ayahs: ayah %d has no pause inside its window — left whole'
                  % entry['ayah'], file=sys.stderr)
            ayahs.append(entry)
            new_bounds.append(end)
            continue
        cut_t = min(inside, key=lambda p: abs((p[0] + p[1]) / 2 - target))
        cut_t = round((cut_t[0] + cut_t[1]) / 2, 3)
        ayahs.append(dict(entry, fragments=frags[:k], translation=' '.join(words[:cut])))
        ayahs.append(dict(entry, fragments=frags[k:], translation=' '.join(words[cut:])))
        new_bounds.extend([cut_t, end])
        print('split-ayahs: ayah %d -> frames %d+%d lines, cut at %.2fs (pause %.2f-%.2f)'
              % (entry['ayah'], k, len(frags) - k, cut_t,
                 [p for p in P if abs((p[0] + p[1]) / 2 - cut_t) < 0.01][0][0],
                 [p for p in P if abs((p[0] + p[1]) / 2 - cut_t) < 0.01][0][1]))

    if len(new_bounds) != len(ayahs) + 1:
        sys.exit('split-ayahs: %d bounds for %d frames' % (len(new_bounds), len(ayahs)))
    out_data = dict(data, ayahs=ayahs)
    out_tl = dict(tl, bounds=new_bounds)
    json.dump(out_data, open(a.data_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    json.dump(out_tl, open(a.timeline_out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('split-ayahs: %d frames, %.2fs' % (len(ayahs), new_bounds[-1]))


if __name__ == '__main__':
    main()
