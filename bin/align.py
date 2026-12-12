#!/usr/bin/env python3
"""Align one continuous recitation file to its ayahs (no per-ayah audio, no timings).

The reciter pauses at ayah ends, so every silence is a candidate boundary. A DP
picks exactly (ayahs-1) boundaries out of the candidates, preferring long
silences and matching each ayah's share of the total time to its share of the
text. The fit error is printed so a human can judge whether the alignment is
trustworthy — it is never silently assumed.

  python3 bin/align.py --audio ch79.mp3 --surah 79 --data work/data.json --out work/timeline.json
"""
import argparse
import json
import re
import subprocess
import sys
import urllib.request


def probe_duration(path):
    return float(subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
        capture_output=True, text=True).stdout.strip())


def silences(path, noise, min_sil):
    out = subprocess.run(
        ['ffmpeg', '-hide_banner', '-i', path, '-af',
         'silencedetect=noise=%s:d=%s' % (noise, min_sil), '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', out)]
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', out)]
    pairs = []
    for i, s in enumerate(starts):
        e = ends[i] if i < len(ends) else None
        if e is not None and e > s:
            pairs.append((s, e))
    return pairs


def arabic_text_lengths(surah):
    url = 'https://api.alquran.cloud/v1/surah/%d/quran-uthmani' % surah
    with urllib.request.urlopen(url, timeout=60) as r:
        data = json.loads(r.read().decode())
    return [len(a['text']) for a in data['data']['ayahs']]


def align(dur, cands, weights, share):
    """Pick len(share)-1 cuts, monotonically increasing, minimising duration error."""
    n = len(share)
    m = len(cands)
    INF = float('inf')
    # cost[i][j]: best cost for placing cut #i (0-based) at candidate j
    cost = [[INF] * m for _ in range(n - 1)]
    back = [[-1] * m for _ in range(n - 1)]

    def seg_cost(t0, t1, k):
        actual = t1 - t0
        expected = share[k] * dur
        if actual <= 0.2:
            return INF
        rel = (actual - expected) / max(expected, 0.5)
        return rel * rel

    for j in range(m):
        c = seg_cost(0.0, cands[j], 0)
        cost[0][j] = c - 0.15 * weights[j]
    for i in range(1, n - 1):
        for j in range(m):
            best, bj = INF, -1
            for p in range(j):
                if cost[i - 1][p] == INF:
                    continue
                v = cost[i - 1][p] + seg_cost(cands[p], cands[j], i) - 0.15 * weights[j]
                if v < best:
                    best, bj = v, p
            cost[i][j] = best
            back[i][j] = bj

    best, bj = INF, -1
    for j in range(m):
        if cost[n - 2][j] == INF:
            continue
        v = cost[n - 2][j] + seg_cost(cands[j], dur, n - 1)
        if v < best:
            best, bj = v, j
    if bj < 0:
        sys.exit('align: no feasible alignment')

    cuts = [bj]
    for i in range(n - 2, 0, -1):
        cuts.append(back[i][cuts[-1]])
    cuts.reverse()
    return [cands[c] for c in cuts], best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--noise', default='-30dB')
    ap.add_argument('--min-silence', type=float, default=0.15)
    ap.add_argument('--lead', type=float, default=0.0)
    ap.add_argument('--json', default='')
    args = ap.parse_args()

    dur = probe_duration(args.audio)
    sil = silences(args.audio, args.noise, args.min_silence)
    data = json.load(open(args.data, encoding='utf-8'))
    n = data['ayahCount']

    lens = arabic_text_lengths(args.surah)
    if len(lens) != n:
        sys.exit('align: text has %d ayahs, data has %d' % (len(lens), n))
    total = float(sum(lens))
    share = [l / total for l in lens]

    # candidate cuts: silence midpoints, outside the first/last second
    cands, weights = [], []
    for s, e in sil:
        mid = (s + e) / 2.0
        if 0.5 < mid < dur - 0.5:
            cands.append(mid)
            weights.append(e - s)

    report = {
        'audio': args.audio, 'duration': round(dur, 3), 'ayahs': n,
        'silences_found': len(sil), 'candidates': len(cands),
    }
    if len(cands) < n - 1:
        report['error'] = 'not enough silences: %d candidates for %d ayahs' % (len(cands), n)
        print(json.dumps(report, ensure_ascii=False, indent=1))
        sys.exit(1)

    cuts, cost = align(dur, cands, weights, share)
    bounds = [0.0] + [round(c, 3) for c in cuts] + [round(dur, 3)]

    # fit quality
    devs = []
    for i in range(n):
        expected = share[i] * dur
        actual = bounds[i + 1] - bounds[i]
        devs.append((actual - expected) / max(expected, 0.5))
    worst = sorted(range(n), key=lambda i: -abs(devs[i]))[:5]
    report.update({
        'cost': round(cost, 3),
        'mean_abs_rel_error': round(sum(abs(d) for d in devs) / n, 4),
        'worst_ayahs': [{'ayah': i + 1, 'seconds': round(bounds[i + 1] - bounds[i], 2),
                         'expected': round(share[i] * dur, 2), 'rel_err': round(devs[i], 3)} for i in worst],
        'cuts_in_silence': len(cuts),
    })

    if args.out:
        json.dump({'durs': [bounds[i + 1] - bounds[i] for i in range(n)],
                   'off': [bounds[i] for i in range(n)],
                   'starts': [bounds[i] + args.lead for i in range(n)],
                   'ends': [bounds[i + 1] for i in range(n)],
                   'bounds': bounds, 'total': round(dur, 3)},
                  open(args.out, 'w'), indent=1)
    if args.json:
        json.dump(report, open(args.json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
