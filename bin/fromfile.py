#!/usr/bin/env python3
"""Rebuild a render's inputs from a surah data file, so nothing is re-derived.

  python3 bin/fromfile.py --file surahs/078.json \
      --data-out work/data.json --timeline-out work/timeline.json

Prints the audio URL on the first line, then a one-line summary. The data file
already carries the printed mushaf lines, the translation, the basmala window and
every ayah window, so a render with it needs no network and no alignment pass.
"""
import argparse
import json
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--file', required=True)
    ap.add_argument('--data-out', required=True)
    ap.add_argument('--timeline-out', required=True)
    args = ap.parse_args()

    f = json.load(open(args.file, encoding='utf-8'))
    if f.get('schema') != 'athar-surah/1':
        sys.exit('fromfile: unexpected schema %r' % f.get('schema'))

    ayahs = f['ayahs']
    count = len(ayahs)
    data = {
        'surah': f['surah'],
        'ayahCount': count,
        'translation': (f.get('text', {}).get('translation', {}) or {}).get('name', 'pickthall'),
        'basmala': ({'text': '\uFCAA\uFCAB\uFCAE\uFCB4',
                     'fontFamily': 'mushaf-surah-names-v4',
                     'fontFile': 'surah_names.woff2'} if f.get('basmala') else None),
        'lines': f['lines'],
        'ayahs': [{'ayah': a['number'],
                   'translation': a.get('translation', ''),
                   'fragments': a.get('mushaf', [])} for a in ayahs],
    }
    bounds = [round(a['start'], 3) for a in ayahs] + [round(ayahs[-1]['end'], 3)]
    timeline = {
        'bounds': bounds,
        'total': round(ayahs[-1]['end'], 3),
        'method': (f.get('timing', {}) or {}).get('method', 'surah file'),
    }
    if f.get('basmala'):
        timeline['basmala'] = [f['basmala']['start'], f['basmala']['end']]
        timeline['basmala_method'] = f['basmala'].get('method', 'surah file')

    json.dump(data, open(args.data_out, 'w'), ensure_ascii=False, indent=1)
    json.dump(timeline, open(args.timeline_out, 'w'), ensure_ascii=False, indent=1)
    print((f.get('audio', {}) or {}).get('url', ''))
    print('fromfile: surah %d — %d ayahs, %.2fs, %d mushaf lines'
          % (f['surah'], count, timeline['total'], len(data['lines'])), file=sys.stderr)


if __name__ == '__main__':
    main()
