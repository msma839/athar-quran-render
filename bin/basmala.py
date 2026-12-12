#!/usr/bin/env python3
"""Give the basmala its own window at the head of a timeline.

Almost every recitation opens with the basmala, which belongs to no ayah's text.
A timeline whose first ayah starts at 0:00 therefore shows ayah 1's words while
the reciter is still on the basmala. This moves the first cut onto the pause that
ends the basmala, and records the window it occupies so the basmala can be shown
on its own.

  python3 bin/basmala.py --audio ch108.mp3 --timeline timelines/108.json \
      --surah 108 --out timelines/108.json

Surah 1 carries the basmala as its first ayah and surah 9 has none, so both are
left alone. If the recording has no basmala the timeline is written back
unchanged and the report says so — nothing is invented.
"""
import argparse
import json
import re
import subprocess
import sys


def probe_duration(path):
    return float(subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
        capture_output=True, text=True).stdout.strip())


def silences(path, noise='-30dB', min_sil=0.3):
    out = subprocess.run(
        ['ffmpeg', '-hide_banner', '-i', path, '-af',
         'silencedetect=noise=%s:d=%s' % (noise, min_sil), '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', out)]
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', out)]
    pairs = []
    for i, s in enumerate(starts):
        if i < len(ends) and ends[i] > s:
            pairs.append((s, ends[i]))
    return pairs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--out', default='')
    ap.add_argument('--json', default='')
    ap.add_argument('--min-pause', type=float, default=0.45,
                    help='shortest silence that can end the basmala')
    ap.add_argument('--min-length', type=float, default=2.5,
                    help='shortest plausible basmala (seconds of recitation)')
    ap.add_argument('--max-length', type=float, default=14.0,
                    help='longest plausible basmala (seconds of recitation)')
    ap.add_argument('--min-ayah-window', type=float, default=1.2,
                    help='seconds ayah 1 must keep after the basmala window')
    args = ap.parse_args()

    tl = json.load(open(args.timeline, encoding='utf-8'))
    out = args.out or args.timeline
    report = {'audio': args.audio, 'surah': args.surah, 'timeline': args.timeline}

    if args.surah in (1, 9):
        report['skipped'] = ('surah 1: the basmala is ayah 1' if args.surah == 1
                             else 'surah 9 has no basmala')
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return

    if tl.get('basmala'):
        report['skipped'] = 'timeline already has a basmala window'
        report['basmala'] = tl['basmala']
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return

    bounds = tl['bounds']
    first = bounds[1]
    sils = silences(args.audio)

    cands = []
    for s, e in sils:
        mid = (s + e) / 2.0
        if e - s < args.min_pause:
            continue
        if not (0.8 < mid < first - 0.3):
            continue
        if not (args.min_length <= mid <= args.max_length):
            continue
        cands.append((s, e, mid))

    # Some reciters run the basmala straight into ayah 1 with only a breath
    # between them (surah 78: speech 1.09-6.27 with a 0.21s dip at 3.45, while
    # the only full stop is at 6.79 — the pause AFTER ayah 1). So collect pauses
    # at the normal threshold and at a quieter one, and take the earliest that
    # still leaves ayah 1 a real window.
    for noise, min_sil in (('-30dB', args.min_pause), ('-20dB', 0.08)):
        for s0, e0 in silences(args.audio, noise=noise, min_sil=min_sil):
            mid0 = (s0 + e0) / 2.0
            if e0 - s0 < min_sil:
                continue
            if not (0.8 < mid0 < first - 0.3):
                continue
            if not (args.min_length <= mid0 <= args.max_length):
                continue
            if all(abs(mid0 - c[2]) > 0.05 for c in cands):
                cands.append((s0, e0, mid0, noise))
    cands.sort(key=lambda c: c[2])

    pick = None
    for s0, e0, mid0, noise in cands:
        if first - mid0 >= args.min_ayah_window:
            pick = (s0, e0, mid0, noise)
            break

    if pick is None:
        if cands:
            s0, e0, mid0, noise = cands[0]
            report['error'] = ('the only pause that could end a basmala leaves ayah 1 %.2fs '
                               '(cut %.2f, first cut %.2f) — the timeline itself needs re-cutting'
                               % (first - mid0, mid0, first))
        else:
            report['error'] = ('no pause that could end a basmala (first ayah window 0-%.2fs)'
                               % first)
        report['basmala'] = None
        json.dump(tl, open(out, 'w'), ensure_ascii=False, indent=1)
        print(json.dumps(report, ensure_ascii=False, indent=1))
        return

    s, e, mid, noise = pick
    cut = round(mid, 3)
    tl['basmala'] = [0.0, cut]
    tl['bounds'] = [cut] + [round(b, 3) for b in bounds[1:]]
    tl['basmala_method'] = ('first pause after the opening (silence %.2f-%.2f at %s)'
                            % (s, e, noise))
    json.dump(tl, open(out, 'w'), ensure_ascii=False, indent=1)

    report.update({
        'basmala': tl['basmala'],
        'pause': [round(s, 3), round(e, 3)],
        'first_ayah_window': [cut, tl['bounds'][1]],
        'candidates': len(cands),
        'total': tl.get('total') or round(probe_duration(args.audio), 3),
    })
    if args.json:
        json.dump(report, open(args.json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
