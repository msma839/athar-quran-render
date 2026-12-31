#!/usr/bin/env python3
"""One timing file per surah, plus the per-ayah audio clips.

محمد's rule: every surah keeps a single file listing, for each ayah, where its
audio starts and ends, where its card starts, and the difference between the
two. The same run can cut the recitation into one clip per ayah, named
NNN-AAA.mp3, so a later style change never needs the audio cut again.

  python3 bin/surah_timings.py --surah 36 \
      --timeline /tmp/tl036.json --audio /tmp/036.mp3 \
      --clips-dir /downloads/athar-036-ya-sin

The timeline is the surah's timeline.json (the one the render uploads to R2:
ayah bounds in the source recitation, the basmala span, the total). The
per-ayah card times come from surahs/NNN-timing-check.json, which the render
writes. Without --timeline the file is fetched from R2 with --r2-prefix.
"""
import argparse
import csv
import json
import os
import subprocess
import sys
import urllib.request

R2 = 'https://pub-262c19b1ff51461c93deaf719339cc86.r2.dev'


def fetch_json(src):
    if os.path.exists(src):
        with open(src, encoding='utf-8') as f:
            return json.load(f)
    url = src if src.startswith('http') else R2 + '/' + src.lstrip('/')
    # Cloudflare answers a bare urllib User-Agent with 403 on the public bucket
    req = urllib.request.Request(url, headers={'User-Agent': 'athar-agent/1.0'})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read().decode('utf-8'))


def timing_rows(surah):
    for name in ('%03d-timing-check.json' % surah, '%d-timing-check.json' % surah):
        path = os.path.join('surahs', name)
        if os.path.exists(path):
            data = json.load(open(path, encoding='utf-8'))
            return [r for r in data['rows'] if str(r.get('card', '')).startswith('ayah')]
    sys.exit('surah_timings: no surahs/%03d-timing-check.json — run the render first' % surah)


def audio_url(surah, override):
    if override:
        return override
    path = 'surahs.json'
    if os.path.exists(path):
        data = json.load(open(path, encoding='utf-8'))
        url = (data.get(str(surah)) or {}).get('audio')
        if url:
            return url
    sys.exit('surah_timings: no audio URL for surah %d (pass --audio-url)' % surah)


def download(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 1024:
        return dst
    req = urllib.request.Request(url, headers={'User-Agent': 'athar-agent/1.0'})
    with urllib.request.urlopen(req, timeout=180) as r, open(dst, 'wb') as f:
        f.write(r.read())
    return dst


def build(surah, slug, rows, timeline):
    bounds = timeline['bounds']
    total = float(timeline['total'])
    basmala = timeline.get('basmala')
    out = []
    for i, row in enumerate(rows):
        # bounds[0] is the recitation onset: it opens with the basmala, so ayah 1
        # starts where the basmala ends (or at bounds[0] when there is none).
        start = float(bounds[i]) if i > 0 else (float(basmala[1]) if basmala else float(bounds[0]))
        end = float(bounds[i + 1]) if i + 1 < len(bounds) else total
        end = min(end, total)
        out.append({
            'ayah': i + 1,
            'audio_start_source': round(start, 3),
            'audio_end_source': round(end, 3),
            'audio_start_video': round(float(row['audio_onset']), 3),
            'audio_end_video': round(float(row['audio_onset']) + float(row['duration']), 3),
            'card_start': round(float(row['card_start']), 3),
            'delta': round(float(row['offset']), 3),
        })
    return out


def fetch_text(surah):
    """The ayah text for the zip: Uthmani Arabic and the Pickthall translation."""
    out = []
    for edition in ('quran-uthmani', 'en.pickthall'):
        url = 'https://api.alquran.cloud/v1/surah/%d/%s' % (surah, edition)
        req = urllib.request.Request(url, headers={'User-Agent': 'athar-agent/1.0'})
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.loads(r.read().decode('utf-8'))['data']
        out.append([(a['numberInSurah'], a['text']) for a in data['ayahs']])
    arabic, english = out
    rows = [{'ayah': n, 'arabic': t, 'english': english[i][1]}
            for i, (n, t) in enumerate(arabic)]
    # the edition carries the basmala at the head of ayah 1; the cards show it on
    # its own, so the ayah text starts after it (surah 1 keeps it: it is ayah 1)
    if surah not in (1, 9) and rows:
        tokens = rows[0]['arabic'].split()
        if len(tokens) > 4 and tokens[0].startswith('بِسْمِ'):
            rows[0]['arabic'] = ' '.join(tokens[4:])
    return rows


def write_text(surah, ayat, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, '%03d-ayat' % surah)
    with open(stem + '.json', 'w', encoding='utf-8') as f:
        json.dump({'surah': surah, 'ayahs': ayat}, f, ensure_ascii=False, indent=1)
    with open(stem + '.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=['ayah', 'arabic', 'english'])
        w.writeheader()
        w.writerows(ayat)
    return stem


def write_files(surah, slug, data, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    stem = os.path.join(out_dir, '%03d-timings' % surah)
    with open(stem + '.json', 'w', encoding='utf-8') as f:
        json.dump({'surah': surah, 'slug': slug, 'ayahs': data}, f, ensure_ascii=False, indent=1)
    with open(stem + '.csv', 'w', newline='', encoding='utf-8') as f:
        w = csv.DictWriter(f, fieldnames=list(data[0]))
        w.writeheader()
        w.writerows(data)
    with open(stem + '.md', 'w', encoding='utf-8') as f:
        f.write('| الآية | بداية الصوت (المصدر) | نهاية الصوت (المصدر) | بداية الصوت (الفيديو) '
                '| نهاية الصوت (الفيديو) | بداية الكارت | الفرق |\n|---|---|---|---|---|---|---|\n')
        for d in data:
            f.write('| %d | %.3f | %.3f | %.3f | %.3f | %.3f | %+.2f |\n' % (
                d['ayah'], d['audio_start_source'], d['audio_end_source'],
                d['audio_start_video'], d['audio_end_video'], d['card_start'], d['delta']))
    return stem


def cut_clips(data, audio, clips_dir):
    os.makedirs(clips_dir, exist_ok=True)
    made = 0
    for d in data:
        out = os.path.join(clips_dir, '%03d-%03d.mp3' % (d['surah'] if 'surah' in d else 0, d['ayah']))
        if os.path.exists(out) and os.path.getsize(out) > 1024:
            continue
        cmd = ['ffmpeg', '-hide_banner', '-loglevel', 'error', '-y',
               '-ss', '%.3f' % d['audio_start_source'], '-to', '%.3f' % d['audio_end_source'],
               '-i', audio, '-c:a', 'libmp3lame', '-q:a', '2', out]
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            sys.exit('surah_timings: ffmpeg failed on %s: %s' % (out, r.stderr[:200]))
        made += 1
    return made


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--slug', default='')
    ap.add_argument('--timeline', required=True, help='path or R2 key (juz-23/athar-036-ya-sin.timeline.json)')
    ap.add_argument('--audio-url', default='')
    ap.add_argument('--audio', default='', help='local recitation mp3 (downloaded when omitted)')
    ap.add_argument('--out-dir', default='surahs')
    ap.add_argument('--clips-dir', default='', help='write NNN-AAA.mp3 clips here (skips cutting when empty)')
    ap.add_argument('--work', default='/tmp')
    ap.add_argument('--no-text', action='store_true',
                    help='skip the per-ayah Arabic + English file')
    args = ap.parse_args()

    rows = timing_rows(args.surah)
    timeline = fetch_json(args.timeline)
    data = build(args.surah, args.slug, rows, timeline)
    stem = write_files(args.surah, args.slug, data, args.out_dir)
    if not args.no_text:
        write_text(args.surah, fetch_text(args.surah), args.out_dir)
    worst = max(abs(d['delta']) for d in data)
    print('%s: %d ayahs, max |delta| %.2f s' % (stem, len(data), worst))

    if args.clips_dir:
        audio = args.audio or download(audio_url(args.surah, args.audio_url),
                                       os.path.join(args.work, '%03d.mp3' % args.surah))
        for d in data:
            d['surah'] = args.surah
        made = cut_clips(data, audio, os.path.join(args.clips_dir, 'clips'))
        print('clips: %d new in %s/clips' % (made, args.clips_dir))


if __name__ == '__main__':
    main()
