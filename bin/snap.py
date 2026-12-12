#!/usr/bin/env python3
"""Snap DTW ayah boundaries onto the nearest real pause in the recitation.

The DTW alignment lands the boundary within a few tenths of a second; the
reciter's actual breath/pause is the ground truth, so each cut is moved to the
minimum of a fine energy envelope inside a small window. The shift is printed so
a large one is visible rather than hidden.

  python3 bin/snap.py --audio ch79.mp3 --timeline timelines/79.json --out timelines/79.json
"""
import argparse
import json
import subprocess
import sys

import numpy as np


def envelope(path, hop_ms=20, sr=16000):
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
                          '-f', 's16le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = int(sr * hop_ms / 1000)
    n = len(x) // hop
    return np.array([np.sqrt((x[i * hop:(i + 1) * hop] ** 2).mean()) for i in range(n)]), hop_ms / 1000.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--window', type=float, default=0.45)
    ap.add_argument('--max-shift', type=float, default=0.40)
    args = ap.parse_args()

    tl = json.load(open(args.timeline, encoding='utf-8'))
    bounds = tl['bounds']
    E, step = envelope(args.audio)
    med = float(np.median(E))
    out = [bounds[0]]
    shifts = []
    for c in bounds[1:-1]:
        i0 = max(0, int((c - args.window) / step))
        i1 = min(len(E), int((c + args.window) / step))
        if i1 <= i0:
            out.append(c)
            continue
        w = E[i0:i1]
        k = int(np.argmin(w)) + i0
        t = k * step
        if w.min() > 0.5 * med or abs(t - c) > args.max_shift:
            out.append(c)          # no clear pause nearby: keep the DTW cut
            shifts.append(0.0)
        else:
            out.append(round(t, 3))
            shifts.append(round(t - c, 3))
    out.append(bounds[-1])
    out = sorted(out)
    tl['bounds'] = out
    tl['snap_shifts'] = shifts
    json.dump(tl, open(args.out, 'w'), ensure_ascii=False, indent=1)

    moved = [s for s in shifts if s != 0.0]
    print(json.dumps({
        'cuts': len(shifts), 'moved': len(moved),
        'max_abs_shift': round(max([abs(s) for s in shifts] or [0]), 3),
        'mean_abs_shift': round(sum(abs(s) for s in shifts) / max(1, len(shifts)), 3),
    }, ensure_ascii=False))


if __name__ == '__main__':
    main()
