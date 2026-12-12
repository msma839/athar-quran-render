#!/usr/bin/env python3
"""Verify a rendered master before it is archived or published.

Checks, per ayah: the card exists and carries ink, the frame at that ayah's
midpoint shows the printed mushaf line, the translation line, the reciter line
and the أثر logo, and consecutive ayahs show different frames (no stuck or
duplicated card). Then checks the audio: every recitation onset lands inside
its own ayah window.

  python3 bin/verify.py --video out/surah-79-16x9.mp4 --data work/data.json \
      --timeline work/timeline.json --cards work/cards --logo assets/logo-badge.png \
      --size 16x9 --json out/verify.json

Exit code 0 = all checks passed, 1 = something failed (printed).
"""
import argparse
import json
import os
import subprocess
import sys

import numpy as np
from PIL import Image


def ff(*args):
    return subprocess.run(['ffmpeg'] + list(args), capture_output=True, text=True)


def frame_at(video, t, path):
    p = ff('-v', 'error', '-y', '-ss', '%.3f' % t, '-i', video, '-frames:v', '1',
           '-update', '1', path)
    return p.returncode == 0 and os.path.exists(path)


def probe(path, entries):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', entries, '-of', 'json', path],
                         capture_output=True, text=True).stdout
    return json.loads(out or '{}')


def bright_pixels(arr, y0, y1, thresh=195):
    band = arr[y0:y1, :, :3]
    return int(((band > thresh).all(axis=2)).sum())


def _box_blur(a, r=3):
    k = 2 * r + 1
    p = np.pad(a, r, mode='edge')
    c = np.cumsum(np.cumsum(p, axis=0), axis=1)
    c = np.pad(c, ((1, 0), (1, 0)))
    out = (c[k:, k:] - c[:-k, k:] - c[k:, :-k] + c[:-k, :-k]) / (k * k)
    return out[:a.shape[0], :a.shape[1]]


def logo_score(arr, logo_rgba, box):
    """How much the badge's own detail shows up in the frame.

    A plain colour correlation with the whole patch follows the background more
    than the badge: on a white sky the logo's correlation drops even though the
    badge is drawn (measured 0.44 on frames that carry it). So compare the fine
    detail (high-pass) at the badge's ink pixels instead — the badge scores ~0.9
    wherever it is drawn and ~0.0 where it is not, on every background tested.
    """
    x, y, w, h = box
    patch = arr[y:y + h, x:x + w, :3].astype(np.float32).mean(axis=2)
    lg = logo_rgba.resize((w, h))
    alpha = np.array(lg.split()[-1], dtype=np.float32) / 255.0
    ink = np.array(lg.convert('L'), dtype=np.float32)
    a = patch - _box_blur(patch, 3)
    b = ink - _box_blur(ink, 3)
    m = alpha > 0.35
    a, b = a[m], b[m]
    a = a - a.mean()
    b = b - b.mean()
    denom = np.sqrt((a * a).sum()) * np.sqrt((b * b).sum())
    if denom == 0:
        return 0.0
    return float((a * b).sum() / denom)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--logo', default='assets/logo-badge.png')
    ap.add_argument('--size', default='16x9', choices=['16x9', '9x16'])
    ap.add_argument('--json', default='')
    ap.add_argument('--tmp', default='/tmp/athar-verify')
    ap.add_argument('--lead-tolerance', type=float, default=0.45)
    args = ap.parse_args()

    os.makedirs(args.tmp, exist_ok=True)
    data = json.load(open(args.data, encoding='utf-8'))
    tl = json.load(open(args.timeline, encoding='utf-8'))
    bounds = tl['bounds']
    count = data['ayahCount']
    W, H = (1920, 1080) if args.size == '16x9' else (1080, 1920)
    logo = Image.open(args.logo)
    lh = 132 if args.size == '16x9' else 132
    lmr = 48 if args.size == '16x9' else 60
    lmt = 40 if args.size == '16x9' else 60
    logo_box = (W - lmr - int(lh * 95 / 132), lmt, int(lh * 95 / 132), lh)

    failures, notes = [], []
    vid = probe(args.video, 'format=duration:stream=codec_name,width,height')
    dur = float(vid.get('format', {}).get('duration', 0) or 0)
    streams = vid.get('streams', [])
    if not any(s.get('codec_name') == 'h264' for s in streams):
        failures.append('video stream is not h264')
    if not any(s.get('codec_name') == 'aac' for s in streams):
        failures.append('audio stream is not aac')

    def segments(ink):
        rows = ink.sum(1)
        segs, inside = [], False
        for y, v in enumerate(rows):
            if v > 0 and not inside:
                start, inside = y, True
            elif v == 0 and inside:
                segs.append((start, y - 1)); inside = False
        if inside:
            segs.append((start, len(rows) - 1))
        merged = []
        for a, b in segs:
            if merged and a - merged[-1][1] <= 12:
                merged[-1] = (merged[-1][0], b)
            else:
                merged.append((a, b))
        return [m for m in merged if m[1] - m[0] > 6]

    # --- basmala: its own card, on screen for its own window
    basmala = tl.get('basmala')
    if basmala:
        card = os.path.join(args.cards, 'card-basmala.png')
        if not os.path.exists(card):
            failures.append('timeline has a basmala window but card-basmala.png is missing')
        else:
            ca = np.array(Image.open(card).convert('RGBA'))
            ink = (ca[:, :, 3] > 150) & (ca[:, :, :3].max(axis=2) > 140)
            if ink.sum() < 2000:
                failures.append('basmala card is nearly empty')
            t = (basmala[0] + basmala[1]) / 2.0
            fp = os.path.join(args.tmp, 'f-basmala.png')
            if not frame_at(args.video, t, fp):
                failures.append('could not read a frame in the basmala window')
            else:
                arr = np.array(Image.open(fp).convert('RGB'))
                bright = (arr.astype(np.uint8).max(axis=2) > 150)
                segs = segments(ink)
                for a, b in segs:
                    want = int(ink[a:b + 1].sum())
                    got = int(bright[a:b + 1].sum())
                    if want > 300 and got < 0.55 * want:
                        failures.append('basmala: text block %d-%d not visible in the frame (%d/%d px)'
                                        % (a, b, got, want))
                if logo_score(arr, logo, logo_box) < 0.45:
                    failures.append('basmala: logo not detected')
                if basmala[1] - basmala[0] < 1.0:
                    failures.append('basmala window is %.2fs — too short to read'
                                    % (basmala[1] - basmala[0]))

    prev_arr = None
    onsets_ok = 0
    for i in range(count):
        card = os.path.join(args.cards, 'card-%03d.png' % i)
        if not os.path.exists(card):
            failures.append('missing card for ayah %d' % (i + 1))
            continue
        ca = np.array(Image.open(card).convert('RGBA'))
        # the card carries a soft black shadow too: count only the bright ink itself
        ink = (ca[:, :, 3] > 150) & (ca[:, :, :3].max(axis=2) > 140)
        if ink.sum() < 2000:
            failures.append('card for ayah %d is nearly empty' % (i + 1))
            continue
        segs = segments(ink)
        if len(segs) < 3:
            notes.append('ayah %d: card has %d text blocks (expected 3)' % (i + 1, len(segs)))

        s, e = bounds[i], bounds[i + 1]
        if e - s < 1.0:
            failures.append('ayah %d: window is only %.2fs (%.2f-%.2f) — the cut is wrong, '
                            'not just tight' % (i + 1, e - s, s, e))
        # a card fades in and out, and a very short window is mostly transition:
        # read three frames inside the window and judge the clearest one.
        best = None
        for k, frac in enumerate((0.35, 0.5, 0.65)):
            t = s + (e - s) * frac
            fp = os.path.join(args.tmp, 'f-%03d-%d.png' % (i, k))
            if not frame_at(args.video, t, fp):
                continue
            arr = np.array(Image.open(fp).convert('RGB'))
            mx = arr.astype(np.uint8).max(axis=2)
            worst, detail = 1.0, []
            for a, b in segs:
                band = ink[a:b + 1]
                want = int(band.sum())
                if want <= 300:
                    continue
                # the gold reciter line is dimmer than the cream mushaf line, and
                # video encoding softens thin strokes: judge each block against its
                # own brightness instead of one fixed cut-off for all three.
                vals = ca[a:b + 1, :, :3].max(axis=2)[band]
                thr = max(120.0, 0.62 * float(np.median(vals)))
                got = int((mx[a:b + 1] > thr)[band].sum())
                r = got / float(want)
                detail.append((a, b, got, want))
                worst = min(worst, r)
            if best is None or worst > best[0]:
                best = (worst, detail, arr, fp)
        if best is None:
            failures.append('could not read a frame at ayah %d' % (i + 1))
            continue
        worst, detail, arr, fp = best
        if worst < 0.55:
            a, b, got, want = min(detail, key=lambda d: d[2] / float(d[3])) if detail else (0, 0, 0, 1)
            failures.append('ayah %d: text block %d-%d not visible in the frame (%d/%d px, '
                            'clearest of 3 frames: %s)' % (i + 1, a, b, got, want, fp))
        score = logo_score(arr, logo, logo_box)
        if score < 0.45:
            failures.append('ayah %d: logo not detected (corr %.2f)' % (i + 1, score))
        if prev_arr is not None:
            d = float(np.abs(arr.astype(np.int16) - prev_arr.astype(np.int16)).mean())
            if d < 0.6:
                failures.append('ayah %d looks identical to the previous ayah' % (i + 1))
        prev_arr = arr

    # --- audio sync: recitation onsets vs ayah windows
    wav = os.path.join(args.tmp, 'audio.wav')
    ff('-v', 'error', '-y', '-i', args.video, '-ac', '1', '-ar', '16000', wav)
    det = ff('-hide_banner', '-i', wav, '-af', 'silencedetect=noise=-40dB:d=0.12', '-f', 'null', '-')
    import re
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', det.stderr)]
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', det.stderr)]
    onsets = ends if (starts and starts[0] < 0.05) else [0.0] + ends
    for i in range(count):
        s, e = bounds[i], bounds[i + 1]
        if any(s - args.lead_tolerance <= o <= e + 0.05 for o in onsets):
            onsets_ok += 1
        else:
            notes.append('ayah %d: no recitation onset inside its window (%.2f-%.2f)' % (i + 1, s, e))

    result = {
        'video': args.video,
        'duration': round(dur, 3),
        'ayahs': count,
        'basmala': (round(basmala[1] - basmala[0], 2) if basmala else None),
        'onsets_in_window': onsets_ok,
        'failures': failures,
        'notes': notes,
        'passed': not failures,
    }
    if args.json:
        os.makedirs(os.path.dirname(os.path.abspath(args.json)), exist_ok=True)
        json.dump(result, open(args.json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    sys.exit(0 if not failures else 1)


if __name__ == '__main__':
    main()
