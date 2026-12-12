#!/usr/bin/env python3
"""Write one surah's data file: text, translation, timings, sources — everything
a render needs, and everything a later edit (another translation, a tafsir line)
would want to change without re-deriving anything.

  python3 bin/surahfile.py --surah 78 --data work/surah-78/data.json \
      --timeline work/surah-78/timeline.json --audio work/surah-78/recitation.mp3 \
      --out surahs/078.json

The file carries the printed mushaf lines (page, line, word glyphs) as well, so a
render with this file present needs no network and no alignment pass.
"""
import argparse
import datetime
import json
import os
import re
import subprocess
import sys
import urllib.request

NAMES = {
    78: ('النبأ', 'An-Naba'), 79: ('النازعات', "An-Nazi'at"), 80: ('عبس', 'Abasa'),
    81: ('التكوير', 'At-Takwir'), 82: ('الانفطار', 'Al-Infitar'), 83: ('المطففين', 'Al-Mutaffifin'),
    84: ('الانشقاق', 'Al-Inshiqaq'), 85: ('البروج', 'Al-Buruj'), 86: ('الطارق', 'At-Tariq'),
    87: ('الأعلى', "Al-A'la"), 88: ('الغاشية', 'Al-Ghashiyah'), 89: ('الفجر', 'Al-Fajr'),
    90: ('البلد', 'Al-Balad'), 91: ('الشمس', 'Ash-Shams'), 92: ('الليل', 'Al-Layl'),
    93: ('الضحى', 'Ad-Duha'), 94: ('الشرح', 'Ash-Sharh'), 95: ('التين', 'At-Tin'),
    96: ('العلق', 'Al-Alaq'), 97: ('القدر', 'Al-Qadr'), 98: ('البينة', 'Al-Bayyinah'),
    99: ('الزلزلة', 'Az-Zalzalah'), 100: ('العاديات', 'Al-Adiyat'),
    101: ('القارعة', "Al-Qari'ah"), 102: ('التكاثر', 'At-Takathur'), 103: ('العصر', 'Al-Asr'),
    104: ('الهمزة', 'Al-Humazah'), 105: ('الفيل', 'Al-Fil'), 106: ('قريش', 'Quraysh'),
    107: ('الماعون', "Al-Ma'un"), 108: ('الكوثر', 'Al-Kawthar'), 109: ('الكافرون', 'Al-Kafirun'),
    110: ('النصر', 'An-Nasr'), 111: ('المسد', 'Al-Masad'), 112: ('الإخلاص', 'Al-Ikhlas'),
    113: ('الفلق', 'Al-Falaq'), 114: ('الناس', 'An-Nas'),
}

RECITER = {
    'slug': 'aaqib-azeez',
    'label': 'عاقب عزيز',
    'label_en': 'Aaqib Azeez',
    'license': 'CC0-1.0',
    'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/',
    'source': 'Wikimedia Commons',
}


def probe_duration(path):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration',
                          '-of', 'csv=p=0', path], capture_output=True, text=True).stdout
    return round(float(out.strip()), 3)


def silences(path, noise='-30dB', min_sil=0.2):
    out = subprocess.run(
        ['ffmpeg', '-hide_banner', '-i', path, '-af',
         'silencedetect=noise=%s:d=%s' % (noise, min_sil), '-f', 'null', '-'],
        capture_output=True, text=True).stderr
    starts = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', out)]
    ends = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', out)]
    return [(s, ends[i]) for i, s in enumerate(starts) if i < len(ends) and ends[i] > s]


def strip_basmala(text, surah):
    """alquran.cloud folds the basmala into ayah 1 of most surahs; it belongs to
    the surah header, not the ayah, so it comes back out (surah 1 keeps it)."""
    if surah == 1 or not text:
        return text
    words = text.split()
    if len(words) > 4 and words[0].startswith(('بِسْم', 'بسم')):
        return ' '.join(words[4:])
    return text


def arabic_ayahs(surah):
    """The readable ayah text (the card renderer uses glyph codes instead)."""
    url = 'https://api.alquran.cloud/v1/surah/%d/quran-uthmani' % surah
    try:
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.loads(r.read().decode())
        return {a['numberInSurah']: strip_basmala(a['text'], surah)
                for a in data['data']['ayahs']}
    except Exception as e:  # offline build: the file still renders, text stays empty
        print('surahfile: arabic text unavailable (%s)' % e)
        return {}


def srt_time(t):
    ms = int(round(t * 1000))
    h, ms = divmod(ms, 3600000)
    m, ms = divmod(ms, 60000)
    sec, ms = divmod(ms, 1000)
    return '%02d:%02d:%02d,%03d' % (h, m, sec, ms)


def write_srt(path, cues):
    """cues: [(start, end, [lines])] — the usual subtitle file, editable anywhere."""
    with open(path, 'w', encoding='utf-8') as f:
        for i, (s, e, lines) in enumerate(cues, 1):
            f.write('%d\n%s --> %s\n' % (i, srt_time(s), srt_time(e)))
            for line in lines:
                if line:
                    f.write(line + '\n')
            f.write('\n')


def boundary_type(t, sils, tol=0.15):
    """A cut is a real pause when it lands inside a detected silence, else it was
    placed by the fit and is marked as estimated."""
    for s, e in sils:
        if s - tol <= t <= e + tol:
            return 'pause', round(e - s, 2)
    return 'estimated', None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--data', required=True, help='data.json from bin/resolve.mjs')
    ap.add_argument('--timeline', required=True, help='timeline.json with bounds')
    ap.add_argument('--audio', required=True, help='the recitation file the timeline was cut to')
    ap.add_argument('--audio-url', default='')
    ap.add_argument('--out', required=True)
    ap.add_argument('--srt', default='', help='subtitle file to write (default: next to --out)')
    args = ap.parse_args()

    data = json.load(open(args.data, encoding='utf-8'))
    tl = json.load(open(args.timeline, encoding='utf-8'))
    bounds = tl['bounds']
    count = data['ayahCount']
    if len(bounds) != count + 1:
        sys.exit('surahfile: timeline has %d bounds for %d ayahs' % (len(bounds), count))

    ar, en = NAMES.get(args.surah, ('سورة %d' % args.surah, 'Surah %d' % args.surah))
    dur = probe_duration(args.audio)
    sils = silences(args.audio)

    # arabic ayah text from the mushaf lines' own words is glyph codes, so the
    # readable text comes from the translation edition's sibling endpoint; store
    # what the card renderer uses (glyphs) and the readable text side by side.
    tr = {a['ayah']: a.get('translation', '') for a in data['ayahs']}
    ar_text = arabic_ayahs(args.surah)

    ayahs = []
    for i in range(count):
        n = i + 1
        s, e = bounds[i], bounds[i + 1]
        st, sp = boundary_type(s, sils)
        et, ep = boundary_type(e, sils)
        ayahs.append({
            'number': n,
            'start': round(s, 3),
            'end': round(e, 3),
            'duration': round(e - s, 3),
            'start_type': st,
            'start_pause': sp,
            'end_type': et,
            'end_pause': ep,
            'arabic': ar_text.get(n, ''),
            'translation': tr.get(n, ''),
            'mushaf': [{'page': f['page'], 'line': f['line']} for f in data['ayahs'][i]['fragments']],
        })

    out = {
        'schema': 'athar-surah/1',
        'surah': args.surah,
        'name': {'ar': ar, 'en': en},
        'ayah_count': count,
        'audio': {
            'url': args.audio_url or (json.load(open('surahs.json')).get(str(args.surah), {}) or {}).get('audio', ''),
            'duration': dur,
            'source': RECITER['source'],
            'license': RECITER['license'],
            'license_url': RECITER['license_url'],
        },
        'reciter': RECITER,
        'text': {
            'mushaf': 'KFGQPC QPC-V4 (1441H) — printed line glyphs, QUL',
            'translation': {
                'edition': 'en.%s' % data.get('translation', 'pickthall'),
                'name': data.get('translation', 'pickthall'),
                'source': 'https://api.alquran.cloud/v1/surah/%d/en.%s'
                          % (args.surah, data.get('translation', 'pickthall')),
            },
        },
        'basmala': (None if not tl.get('basmala') else {
            'start': tl['basmala'][0], 'end': tl['basmala'][1],
            'type': boundary_type(tl['basmala'][1], sils)[0],
            'method': tl.get('basmala_method', ''),
        }),
        'ayahs': ayahs,
        'lines': data['lines'],
        'timing': {
            'method': tl.get('method') or tl.get('basmala_method') or 'alignment',
            'total': tl.get('total', dur),
            'pause_threshold_db': -30,
            'pause_min_seconds': 0.2,
        },
        'generated_at': datetime.datetime.now().astimezone().isoformat(timespec='seconds'),
        'sources': [
            'التلاوة: عاقب عزيز — CC0، ويكيميديا كومنز',
            'النص والترجمة: alquran.cloud (quran-uthmani + en.%s)'
            % data.get('translation', 'pickthall'),
            'خط المصحف: KFGQPC QPC-V4 عبر @tlawat/mushaf-fonts-qpc-v4',
        ],
    }
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    srt_path = args.srt or os.path.splitext(args.out)[0] + '.srt'
    cues = []
    if out['basmala']:
        cues.append((out['basmala']['start'], out['basmala']['end'],
                     ['بِسْمِ ٱللَّهِ ٱلرَّحْمَٰنِ ٱلرَّحِيمِ']))
    for a in ayahs:
        cues.append((a['start'], a['end'], [a['arabic'], a['translation']]))
    write_srt(srt_path, cues)
    json.dump(out, open(args.out, 'w'), ensure_ascii=False, indent=1)
    est = sum(1 for a in ayahs if 'estimated' in (a['start_type'], a['end_type']))
    print('surahfile: %d — %d ayahs, %.2fs, %d boundaries estimated -> %s + %s'
          % (args.surah, count, dur, est, os.path.basename(args.out), os.path.basename(srt_path)))


if __name__ == '__main__':
    main()
