#!/usr/bin/env python3
"""Give a rendered surah its captions: a sidecar .vtt and a soft-subtitle track
inside the MP4.

  python3 bin/make_captions.py --surah 108 --video out/surah-108-16x9.mp4 \
      --data work/surah-108/data.json --timeline work/surah-108/timeline.json \
      --out-video out/surah-108-16x9-cc.mp4 --out-vtt out/athar-juz-amma-108.vtt

The caption text is plain Arabic (alquran.cloud quran-simple) with the English
translation under it: the Uthmani marks print as empty boxes in many players.
The Uthmani text stays in the surah data file, which is what the cards render.
"""
import argparse
import json
import subprocess
import sys
import urllib.request

BASMALA = 'بسم الله الرحمن الرحيم'


def srt_time(t):
    ms = int(round(max(0.0, t) * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return '%02d:%02d:%02d,%03d' % (h, m, s, ms)


def vtt_time(t):
    return srt_time(t).replace(',', '.')


def arabic(surah):
    url = 'https://api.alquran.cloud/v1/surah/%d/quran-simple' % surah
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.loads(r.read().decode())
        out = {}
        for a in data['data']['ayahs']:
            text = a['text']
            words = text.split()
            if surah != 1 and len(words) > 4 and words[0].startswith('بِسْم'):
                text = ' '.join(words[4:])
            out[a['numberInSurah']] = text
        return out
    except Exception as e:
        print('captions: arabic text unavailable (%s)' % e, file=sys.stderr)
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--video', required=True)
    ap.add_argument('--data', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--out-video', required=True)
    ap.add_argument('--out-vtt', required=True)
    ap.add_argument('--srt', default='')
    args = ap.parse_args()

    data = json.load(open(args.data, encoding='utf-8'))
    tl = json.load(open(args.timeline, encoding='utf-8'))
    bounds = tl['bounds']
    tr = {a['ayah']: a.get('translation', '') for a in data['ayahs']}
    ar = arabic(args.surah)

    cues = []
    if tl.get('basmala'):
        cues.append((tl['basmala'][0], tl['basmala'][1], BASMALA, ''))
    bas = (tl.get('basmala') or [None, None])[1]
    for i in range(len(bounds) - 1):
        start = bounds[i]
        if i == 0 and bas:
            start = max(start, bas)   # the basmala has its own cue; ayah 1 follows it
        cues.append((start, bounds[i + 1], ar.get(i + 1, ''), tr.get(i + 1, '')))

    srt_path = args.srt or (args.out_vtt.rsplit('.', 1)[0] + '.srt')
    with open(srt_path, 'w', encoding='utf-8') as f:
        for n, (s, e, a, t) in enumerate(cues, 1):
            f.write('%d\n%s --> %s\n' % (n, srt_time(s), srt_time(e)))
            if a:
                f.write(a + '\n')
            if t:
                f.write(t + '\n')
            f.write('\n')

    with open(args.out_vtt, 'w', encoding='utf-8') as f:
        f.write('WEBVTT\n\n')
        for s, e, a, t in cues:
            f.write('%s --> %s\n' % (vtt_time(s), vtt_time(e)))
            if a:
                f.write(a + '\n')
            if t:
                f.write(t + '\n')
            f.write('\n')

    # soft subtitle inside the file: video and audio are copied, nothing re-encoded
    cmd = ['ffmpeg', '-v', 'error', '-y', '-i', args.video, '-i', srt_path,
           '-map', '0:v', '-map', '0:a', '-map', '1:s',
           '-c:v', 'copy', '-c:a', 'copy', '-c:s', 'mov_text',
           '-metadata:s:s:0', 'language=ara',
           '-metadata:s:s:0', 'title=Arabic + English',
           '-movflags', '+faststart', args.out_video]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print('captions: ffmpeg failed: %s' % r.stderr[:400], file=sys.stderr)
        return 1

    probe = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                            'stream=index,codec_name,codec_type', '-of', 'csv=p=0',
                            args.out_video], capture_output=True, text=True).stdout
    if 'subtitle' not in probe:
        print('captions: no subtitle stream in the output', file=sys.stderr)
        return 1
    print('%d cues -> %s + %s' % (len(cues), args.out_video, args.out_vtt))
    return 0


if __name__ == '__main__':
    sys.exit(main())
