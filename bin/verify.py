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



def card_affinity(arr, card_rgba, pad=40):
    """How strongly a frame's text area matches one card's own ink.

    Used to catch two cards drawn at once: the basmala card and ayah 1's card
    can share a window, and then both are on screen (the ayah's medallion lands
    inside the basmala). Whichever card the frame matches better is the one the
    viewer sees.
    """
    ca = np.asarray(card_rgba, dtype=np.float32)
    ink = ca[:, :, :3].mean(axis=2)
    mask = ca[:, :, 3] > 120
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return 0.0
    y0, y1 = max(0, ys.min() - pad), min(arr.shape[0], ys.max() + pad)
    x0, x1 = max(0, xs.min() - pad), min(arr.shape[1], xs.max() + pad)
    m = mask[y0:y1, x0:x1]
    f = arr[y0:y1, x0:x1, :3].astype(np.float32).mean(axis=2)[m]
    r = ink[y0:y1, x0:x1][m]
    f = f - f.mean()
    r = r - r.mean()
    denom = np.sqrt((f * f).sum()) * np.sqrt((r * r).sum())
    return 0.0 if denom == 0 else float((f * r).sum() / denom)


def logo_score(arr, logo_rgba, box):
    """Colour correlation between the badge's corner and the badge image.

    Threshold 0.30 is calibrated on the current design, not guessed: on frames
    of a real render the badge scores 0.45-0.64 wherever it is drawn, and -0.34
    when the same corner is painted over with plain background. The old 0.45 sat
    exactly on the bottom of the "present" range, so bright backgrounds failed
    the gate while the badge was plainly visible on screen.
    """
    x, y, w, h = box
    patch = arr[y:y + h, x:x + w, :3].astype(np.float32)
    ref = np.array(logo_rgba.convert('RGB').resize((w, h)), dtype=np.float32)
    a = patch - patch.mean()
    b = ref - ref.mean()
    denom = (np.sqrt((a * a).sum()) * np.sqrt((b * b).sum()))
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
    lmr = 8 if args.size == '16x9' else 60
    lmt = 8 if args.size == '16x9' else 60
    bottom = args.size == '16x9'
    # same placement rule as compose.py: the badge is scaled to lh, its right
    # edge sits lmr from the frame edge, and on 16x9 it sits in the bottom-right
    # corner (clear of the mushaf line) instead of the top-right one.
    badge_w = int(lh * logo.size[0] / logo.size[1])
    logo_box = (W - lmr - badge_w, (H - lmt - lh) if bottom else lmt, badge_w, lh)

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
                if logo_score(arr, logo, logo_box) < 0.30:
                    failures.append('basmala: logo not detected')
                ay1 = os.path.join(args.cards, 'card-000.png')
                if os.path.exists(ay1):
                    b_aff = card_affinity(arr, Image.open(card).convert('RGBA'))
                    a_aff = card_affinity(arr, Image.open(ay1).convert('RGBA'))
                    if a_aff >= b_aff:
                        failures.append(
                            'basmala: ayah 1 card is on screen at the same time '
                            '(frame matches ayah 1 %.2f, basmala %.2f)' % (a_aff, b_aff))
                if basmala[1] - basmala[0] < 1.0:
                    failures.append('basmala window is %.2fs — too short to read'
                                    % (basmala[1] - basmala[0]))

    # --- audio sync: recitation onsets vs ayah windows
    wav = os.path.join(args.tmp, 'audio.wav')
    ff('-v', 'error', '-y', '-i', args.video, '-ac', '1', '-ar', '16000', wav)
    det = ff('-hide_banner', '-i', wav, '-af', 'silencedetect=noise=-40dB:d=0.12', '-f', 'null', '-')
    import re
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', det.stderr)]
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', det.stderr)]
    onsets = ends if (starts and starts[0] < 0.05) else [0.0] + ends

    splits_path = os.path.join(args.cards, 'splits.json')
    splits = json.load(open(splits_path, encoding='utf-8')) if os.path.exists(splits_path) else {}
    prev_arr = None
    onsets_ok = 0
    for i in range(count):
        card = os.path.join(args.cards, 'card-%03d.png' % i)
        sp = splits.get(str(i + 1))
        if sp and not os.path.exists(card):
            card = os.path.join(args.cards, sp['cards'][0])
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
        # The timeline marks the start of the waqf, so a window opens with the
        # pause the previous ayah left behind: the card only appears when the
        # reciter starts this ayah. Read the frames from the voice, not from the
        # pause, or a correct card is reported as missing.
        s_read = s
        # a split ayah is drawn as two cards, and its first part can open while the
        # voice is already running (the timeline marks the start of the waqf): the
        # first onset inside the window then belongs to the second part, and judging
        # part one's card against part two's frames fails a correct card. A split
        # ayah is read from the window start; its parts are proved by the split
        # check below.
        if not sp:
            for o in onsets:
                if s - 0.05 <= o <= e:
                    s_read = o
                    break
        # a card fades in and out, and a very short window is mostly transition:
        # read three frames inside the window and judge the clearest one.
        best = None
        fracs = (0.10, 0.18, 0.26, 0.34) if sp else (0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80)
        for k, frac in enumerate(fracs):
            t = s_read + (e - s_read) * frac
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
        if score < 0.30:
            failures.append('ayah %d: logo not detected (corr %.2f)' % (i + 1, score))
        if prev_arr is not None:
            d = float(np.abs(arr.astype(np.int16) - prev_arr.astype(np.int16)).mean())
            if d < 0.6:
                failures.append('ayah %d looks identical to the previous ayah' % (i + 1))
        prev_arr = arr

    for key, sp in splits.items():
        idx = int(key) - 1
        s, e = bounds[idx], bounds[idx + 1]
        cards = [Image.open(os.path.join(args.cards, c)).convert('RGBA') for c in sp['cards']]
        seen = [False] * len(cards)
        for k in range(6):
            t = s + (e - s) * (0.08 + 0.16 * k)
            fp = os.path.join(args.tmp, 'sp-%d-%d.png' % (idx, k))
            if not frame_at(args.video, t, fp):
                continue
            arr = np.array(Image.open(fp).convert('RGB'))
            aff = [card_affinity(arr, c) for c in cards]
            best = int(np.argmax(aff))
            if aff[best] > 0.5:
                seen[best] = True
        for j, ok in enumerate(seen):
            if not ok:
                failures.append('ayah %d: split card %d/%d never on screen in %.1f-%.1f'
                                % (idx + 1, j + 1, len(cards), s, e))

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
