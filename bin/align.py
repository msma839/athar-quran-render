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

# The basmala as the mushaf prints it, used only to weigh its share of the time.
BASMALA_TEXT = 'بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ'
BASMALA_TEXT_LEN = len(BASMALA_TEXT)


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
        # no ayah is recited in under a second, and the basmala takes several:
        # a cut pair that squeezes a segment that small is a mis-pick, not a fit.
        if actual < 0.9:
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
    ap.add_argument('--basmala', action='store_true',
                    help='the recording opens with a basmala that belongs to no ayah: '
                         'give it its own leading segment')
    ap.add_argument('--json', default='')
    args = ap.parse_args()

    dur = probe_duration(args.audio)
    sil = silences(args.audio, args.noise, args.min_silence)
    data = json.load(open(args.data, encoding='utf-8'))
    n = data['ayahCount']

    lens = arabic_text_lengths(args.surah)
    if len(lens) != n:
        sys.exit('align: text has %d ayahs, data has %d' % (len(lens), n))
    labels = ['ayah %d' % (i + 1) for i in range(n)]
    seg_lens = list(lens)
    if args.basmala:
        # the basmala is recited first and belongs to no ayah, so it is a segment
        # of its own: without it the first ayah's window swallows it.
        seg_lens = [BASMALA_TEXT_LEN] + seg_lens
        labels = ['basmala'] + labels
    nseg = len(seg_lens)
    total = float(sum(seg_lens))
    share = [l / total for l in seg_lens]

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
    if len(cands) < nseg - 1:
        report['error'] = 'not enough silences: %d candidates for %d segments' % (len(cands), nseg)
        print(json.dumps(report, ensure_ascii=False, indent=1))
        sys.exit(1)

    cuts, cost = align(dur, cands, weights, share)
    allb = [0.0] + [round(c, 3) for c in cuts] + [round(dur, 3)]
    basmala = None
    if args.basmala:
        basmala = [0.0, round(cuts[0], 3)]
        bounds = [round(cuts[0], 3)] + [round(c, 3) for c in cuts[1:]] + [round(dur, 3)]
    else:
        bounds = allb

    # fit quality
    devs = []
    for i in range(nseg):
        expected = share[i] * dur
        actual = allb[i + 1] - allb[i]
        devs.append((actual - expected) / max(expected, 0.5))
    worst = sorted(range(nseg), key=lambda i: -abs(devs[i]))[:5]
    report.update({
        'cost': round(cost, 3),
        'mean_abs_rel_error': round(sum(abs(d) for d in devs) / nseg, 4),
        'worst_ayahs': [{'segment': labels[i], 'seconds': round(allb[i + 1] - allb[i], 2),
                         'expected': round(share[i] * dur, 2), 'rel_err': round(devs[i], 3)} for i in worst],
        'cuts_in_silence': len(cuts),
    })
    if basmala:
        report['basmala'] = basmala

    if args.out:
        payload = {'durs': [bounds[i + 1] - bounds[i] for i in range(n)],
                   'off': [bounds[i] for i in range(n)],
                   'starts': [bounds[i] + args.lead for i in range(n)],
                   'ends': [bounds[i + 1] for i in range(n)],
                   'bounds': bounds, 'total': round(dur, 3)}
        if basmala:
            payload['basmala'] = basmala
            payload['basmala_method'] = 'aligned as its own leading segment'
        json.dump(payload, open(args.out, 'w'), indent=1)
    if args.json:
        json.dump(report, open(args.json, 'w'), ensure_ascii=False, indent=1)
    print(json.dumps(report, ensure_ascii=False, indent=1))


if __name__ == '__main__':
    main()
