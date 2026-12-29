#!/usr/bin/env python3
"""Anchor a surah's card boundaries to the silences the reciter actually makes.

The basmala gets its own window: it ends at the end of the first real silence
after its recitation, so the basmala card lasts as long as the basmala is
recited and ayah 1 never inherits the basmala's tail. The remaining ayah
boundaries are then chosen out of the real silence candidates by a DP that
prefers long silences and keeps each ayah's duration close to its share of the
text.

  python3 bin/reanchor.py --audio a78.mp3 --data work/data.json --ayahs 40 --out timeline.json
"""
import argparse
import json
import subprocess
import sys

import numpy as np

BASMALA_TEXT = 'بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ'


def probe_duration(path):
    return float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                                 '-of', 'csv=p=0', path], capture_output=True, text=True).stdout.strip())


def speech_runs(path, rel=0.06, min_sil=0.35, hop=0.02):
    """Speech runs between real pauses.

    The threshold is relative to the file's own loudest moment: a fixed noise
    floor either splits a soft recitation into fragments or swallows a quiet
    pause. A pause has to last min_sil to count.
    """
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000',
                        '-f', 's16le', '-'], capture_output=True)
    raw = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(16000 * hop)
    f = len(raw) // n
    if f == 0:
        return []
    rms = np.sqrt((raw[:f * n].reshape(f, n) ** 2).mean(axis=1))
    t = np.arange(f) * hop
    thr = max(0.01, rel * float(rms.max()))
    voiced = rms > thr
    runs, start = [], None
    for i, v in enumerate(voiced):
        if v and start is None:
            start = i
        if not v and start is not None:
            runs.append((float(t[start]), float(t[i - 1])))
            start = None
    if start is not None:
        runs.append((float(t[start]), float(t[-1])))
    # join runs separated by less than a real pause
    joined = [runs[0]] if runs else []
    for a, b in runs[1:]:
        if a - joined[-1][1] < min_sil:
            joined[-1] = (joined[-1][0], b)
        else:
            joined.append((a, b))
    return joined


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--audio', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--json', default='')
    ap.add_argument('--min-basmala', type=float, default=2.5)
    ap.add_argument('--min-ayah', type=float, default=0.8)
    a = ap.parse_args()

    data = json.load(open(a.data, encoding='utf-8'))
    ayahs = [e for e in data['ayahs']]
    n = len(ayahs)
    runs = speech_runs(a.audio)
    if len(runs) < n + (1 if data.get('basmala') else 0):
        # short ayahs recited in one breath: fewer runs than ayahs is normal in
        # the long surahs, and the boundary search below splits the long runs
        print('reanchor: %d speech runs for %d ayahs — splitting the long runs'
              % (len(runs), n), file=sys.stderr)

    basmala = None
    idx = 0
    if data.get('basmala'):
        # the basmala is the first run, or the first few runs joined by breaths:
        # it ends where the reciter takes his first real pause
        k = 1
        while k < len(runs) and runs[k][0] - runs[k - 1][1] < 0.35:
            k += 1
        basmala = [0.0, round(runs[k - 1][1], 3)]
        if basmala[1] < a.min_basmala:
            sys.exit('reanchor: the basmala came out %.2fs — too short to be real' % basmala[1])
        idx = k

    # remaining runs belong to the ayahs, one run per ayah when the reciter
    # pauses between every two ayahs; long ayahs may hold several runs
    rest = runs[idx:]
    # weight each ayah by how much text it carries: the reciter spends time in
    # proportion to the words, not to the ayah index
    words_by_ayah = {}
    for line in data['lines']:
        for w in line['words']:
            if w.get('kind') == 'word':
                words_by_ayah[w['ayah']] = words_by_ayah.get(w['ayah'], 0) + max(1, len(w['text']))
    weights = [max(1, words_by_ayah.get(e['ayah'], 1)) for e in ayahs]

    # candidate boundaries = ends of the runs (the moment speech stops). When
    # the reciter runs several short ayahs together there are fewer pauses than
    # boundaries, so the longest runs are also cut at even points: the DP keeps
    # every real pause as a boundary first (it is weighted) and only splits a
    # run where the text lengths leave it no choice.
    pairs = [(round(rest[p][1], 3), rest[p + 1][0] - rest[p][1]) for p in range(len(rest) - 1)]
    real = len(pairs)
    # Every run that carries clearly more than one ayah's share of the time also
    # offers split points, so the boundary search is never forced to leave five
    # short ayahs on one card just because the reciter read them in one breath.
    # A real pause still wins (skipping one is penalised), so these only matter
    # where the voice gives the search nothing.
    avg = max(0.5, (rest[-1][1] - rest[0][0]) / max(1, n))
    extra = []
    for i in range(len(rest)):
        a0, b0 = rest[i]
        if b0 - a0 < 1.6 * avg:
            continue
        k = int((b0 - a0) // (0.9 * avg))
        for j in range(1, k + 1):
            extra.append((round(a0 + (b0 - a0) * j / (k + 1), 3), 0.0))
    if len(pairs) + len(extra) < n - 1:
        sys.exit('reanchor: %d candidates for %d boundaries' % (len(pairs) + len(extra), n - 1))
    if extra:
        pairs = sorted(pairs + extra)
        print('reanchor: %d real pauses + %d split points for %d boundaries'
              % (real, len(extra), n - 1))
    cands = [p[0] for p in pairs]
    total = rest[-1][1] - rest[0][0]
    wsum = float(sum(weights))
    target = [total * w / wsum for w in weights]

    # A real pause >= 0.6s inside an ayah's window means the card is holding
    # more than one ayah: a card that spans such a pause leads the voice for the
    # whole ayah that follows. So every such pause is preferred as a boundary
    # before the text weighting gets any say: the DP pays a large penalty for
    # each one it leaves unused. (When a surah has more such pauses than ayah
    # boundaries, the best subset is still chosen by the text fit.)
    BIG = 1000.0
    m_all = len(cands)
    gap = [p[1] for p in pairs]
    PB = [0] * (m_all + 1)
    for p in range(m_all):
        PB[p + 1] = PB[p] + (1 if gap[p] >= 0.6 else 0)

    # DP: choose n-1 boundaries out of cands, keeping cumulative time close to
    # the text-weighted targets
    INF = float('inf')
    m = len(cands)
    dp = [[INF] * (n) for _ in range(m + 1)]
    back = [[-1] * (n) for _ in range(m + 1)]
    dp[0][0] = 0.0
    for i in range(1, m + 1):
        for k in range(1, n):
            # take cands[i-1] as boundary k
            best, arg = INF, -1
            for j in range(0, i):
                if dp[j][k - 1] == INF:
                    continue
                start = rest[0][0] if j == 0 else cands[j - 1]
                dur = cands[i - 1] - start
                skipped = (PB[i - 1] - PB[0]) if j == 0 else (PB[i - 1] - PB[j])
                # a card that holds several ayahs is the worst failure the eye
                # catches, so a window that runs far past its text's share pays
                # again on top of the squared fit — that is what pulls the DP
                # onto a split point inside a long unbroken run.
                over = max(0.0, dur - 2.5 * target[k - 1])
                cost = (dp[j][k - 1] + (dur - target[k - 1]) ** 2 / max(1.0, target[k - 1])
                        + BIG * skipped + 6.0 * over)
                if cost < best:
                    best, arg = cost, j
            dp[i][k] = best
            back[i][k] = arg
    best_k, best_cost = -1, INF
    for i in range(1, m + 1):
        tail = PB[m_all] - PB[i]
        c = dp[i][n - 1] + BIG * tail
        if c < best_cost:
            best_cost, best_k = c, i
    if best_k < 0:
        sys.exit('reanchor: no valid boundary assignment')
    bounds, k, i = [round(rest[-1][1], 3)], n - 1, best_k
    while k > 0:
        bounds.append(round(cands[i - 1], 3))
        i = back[i][k]
        k -= 1
    bounds.append(round(rest[0][0], 3))
    bounds = sorted(bounds)
    # the basmala card stays up until ayah 1's card takes over: a gap of silence
    # with nothing on screen is worse than a card that lingers through the pause.
    # It opens where the voice opens, not at 0: the recording starts with a breath
    # of silence, and a card that shows through that breath leads its own voice.
    if basmala:
        head = round(max(0.0, runs[0][0] - 0.05), 3) if runs else 0.0
        basmala = [head, round(bounds[0], 3)]
    out = {'bounds': bounds, 'basmala': basmala, 'source': 'reanchor', 'audio': a.audio}
    json.dump(out, open(a.out, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    if a.json:
        json.dump({'basmala': basmala, 'bounds': bounds, 'ayah_durations':
                   [round(bounds[i + 1] - bounds[i], 3) for i in range(len(bounds) - 1)],
                   'source': 'reanchor'}, open(a.json, 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    durs = [round(bounds[i + 1] - bounds[i], 2) for i in range(len(bounds) - 1)]
    print('reanchor: basmala %s, %d bounds, first ayahs %s' % (basmala, len(bounds), durs[:8]))
    print('reanchor: shortest ayah %.2fs, longest %.2fs' % (min(durs), max(durs)))
    if min(durs) < a.min_ayah:
        print('reanchor: WARNING an ayah window is under %.1fs' % a.min_ayah)


if __name__ == '__main__':
    main()
