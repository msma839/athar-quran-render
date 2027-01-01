#!/usr/bin/env python3
"""Does each ayah's card actually appear on screen when that ayah is recited?

The old check counted bright pixels inside a band read off the card image, which
fails on cards built from mushaf lines that run across ayah boundaries. This one
compares the frame with the card itself: inside the card's own ink mask, the
frame and the card must look the same (normalised correlation).

    python3 bin/check-cards.py --video out.mp4 --timeline work/timeline.json \
        --cards work/cards --json out/check.json
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image


def ff(*args):
    return subprocess.run(['ffmpeg'] + list(args), capture_output=True, text=True)


def frame_at(video, t, path):
    r = ff('-v', 'error', '-y', '-ss', '%.3f' % t, '-i', video, '-frames:v', '1', path)
    return r.returncode == 0 and os.path.exists(path)


def voice_onsets(video, tmp):
    wav = os.path.join(tmp, 'audio.wav')
    ff('-v', 'error', '-y', '-i', video, '-ac', '1', '-ar', '16000', wav)
    det = ff('-hide_banner', '-i', wav, '-af', 'silencedetect=noise=-40dB:d=0.12', '-f', 'null', '-')
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', det.stderr)]
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', det.stderr)]
    return ends if (starts and starts[0] < 0.05) else [0.0] + ends


def corr(a, b):
    a = a - a.mean()
    b = b - b.mean()
    d = float(np.sqrt((a * a).sum()) * np.sqrt((b * b).sum()))
    return float((a * b).sum() / d) if d else 0.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--threshold', type=float, default=0.55)
    ap.add_argument('--from', dest='t_from', type=float, default=0.0,
                    help='only check ayahs starting after this time (faster on a long surah)')
    ap.add_argument('--to', dest='t_to', type=float, default=1e9)
    ap.add_argument('--json', default='')
    a = ap.parse_args()

    bounds = json.load(open(a.timeline, encoding='utf-8'))['bounds']
    count = len(bounds) - 1
    splits_path = os.path.join(a.cards, 'splits.json')
    splits = json.load(open(splits_path, encoding='utf-8')) if os.path.exists(splits_path) else {}

    tmp = tempfile.mkdtemp(prefix='check-cards-')
    onsets = voice_onsets(a.video, tmp)
    # one pass of frames at 2 fps beats one ffmpeg call per sample: the cards are
    # stable for seconds, so half a second of slack costs nothing
    fr_dir = os.path.join(tmp, 'frames')
    os.makedirs(fr_dir, exist_ok=True)
    t_from = a.t_from
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.2f' % t_from,
                    '-t', '%.2f' % max(1.0, a.t_to - t_from), '-i', a.video,
                    '-vf', 'fps=1,scale=640:-1', os.path.join(fr_dir, '%06d.png')],
                   capture_output=True)
    fr_files = sorted(os.listdir(fr_dir))
    FW = np.array(Image.open(os.path.join(fr_dir, fr_files[0])).convert('L')).shape[1] if fr_files else 1920
    def frame_near(t):
        i = int(round(t - t_from)) - 1
        i = max(0, min(len(fr_files) - 1, i))
        return os.path.join(fr_dir, fr_files[i])
    results, failures = [], []
    for i in range(count):
        if not (a.t_from <= bounds[i] < a.t_to):
            continue
        card = os.path.join(a.cards, 'card-%03d.png' % i)
        sp = splits.get(str(i + 1))
        if sp and not os.path.exists(card):
            card = os.path.join(a.cards, sp['cards'][0])
        if not os.path.exists(card):
            failures.append('ayah %d: no card image' % (i + 1))
            continue
        ca = np.array(Image.open(card).convert('RGBA'))
        ink = ca[:, :, 3] > 150
        if ink.sum() < 2000:
            failures.append('ayah %d: card is nearly empty' % (i + 1))
            continue
        ys, xs = np.where(ink)
        y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
        # work in the frame's own resolution: shrinking the card once is cheap,
        # enlarging every frame is not
        sc = FW / float(ca.shape[1])
        ref = ca[y0:y1, x0:x1, :3].astype(np.float32).mean(axis=2)
        msk = ink[y0:y1, x0:x1]
        ref_img = Image.fromarray(ref.astype(np.uint8)).resize(
            (max(1, int(round((x1 - x0) * sc))), max(1, int(round((y1 - y0) * sc)))))
        msk_img = Image.fromarray((msk * 255).astype(np.uint8)).resize(ref_img.size)
        ref = np.asarray(ref_img, dtype=np.float32)
        mask = np.asarray(msk_img) > 127
        fy0 = int(round(y0 * sc)); fy1 = fy0 + ref.shape[0]
        fx0 = int(round(x0 * sc)); fx1 = fx0 + ref.shape[1]
        s, e = bounds[i], bounds[i + 1]
        start = s
        # a split ayah is drawn as two cards, and its first part can open while the
        # voice is already running: the first onset inside the window then belongs
        # to the second part, and sampling from it reads part two against part
        # one's card (2027-01-01: corr 0.01 on a correct card). A split ayah is
        # sampled from the window start, inside each part's own share.
        if not sp:
            for o in onsets:
                if s - 0.05 <= o <= e:
                    start = o
                    break
        # sample inside the ayah's own window: a short ayah ends before a fixed
        # offset would land, and the next card would be read instead
        span = max(0.0, e - start)
        best = -1.0
        # a split ayah is two cards: the first can be a fifth of the window, so a
        # fixed 0.25/0.45/0.65 grid lands entirely on the second card and the
        # first reads as missing. Sample inside each part's own share instead.
        fracs = (0.25, 0.45, 0.65)
        if sp:
            sh = float(sp['shares'][0])
            fracs = (sh * 0.5, sh * 0.85, min(0.95, sh + (1.0 - sh) * 0.5))
        for frac in fracs:
            t = min(e - 0.1, start + span * frac)
            if t <= start:
                continue
            fp = frame_near(t)
            if not fp or not os.path.exists(fp):
                continue
            fr = np.array(Image.open(fp).convert('L')).astype(np.float32)[fy0:fy1, fx0:fx1]
            if fr.shape != ref.shape:
                continue
            best = max(best, corr(fr[mask], ref[mask]))
        results.append({'ayah': i + 1, 'corr': round(best, 3)})
        if best < a.threshold:
            failures.append('ayah %d: card not on screen (corr %.2f, limit %.2f)'
                            % (i + 1, best, a.threshold))

    out = {'video': a.video, 'ayahs': count, 'threshold': a.threshold,
           'min_corr': round(min(r['corr'] for r in results), 3) if results else None,
           'median_corr': round(float(np.median([r['corr'] for r in results])), 3) if results else None,
           'failures': failures, 'passed': not failures, 'ayahs_detail': results}
    if a.json:
        json.dump(out, open(a.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps({k: out[k] for k in ('ayahs', 'min_corr', 'median_corr', 'passed')}, ensure_ascii=False))
    for f in failures[:10]:
        print('  ' + f)
    if failures:
        print('  ... %d failures total' % len(failures))
    return 0 if not failures else 1


if __name__ == '__main__':
    sys.exit(main())
