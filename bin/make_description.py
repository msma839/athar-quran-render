#!/usr/bin/env python3
"""Write the description that ships beside a surah: recitation, licence, mushaf
font, translation and background credits.

  python3 bin/make_description.py --surah 70 --out out/desc-070.md

The recitation licence is read from assets/recitation-sources.json, which was
filled from the Wikimedia Commons file pages themselves. A CC BY-SA recitation
gets an explicit attribution line and the share-alike note, because that is
what the licence requires of the derived video.
"""
import argparse
import json
import os

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--prefix', default='juz-29')
    ap.add_argument('--seconds', type=float, default=0.0)
    a = ap.parse_args()

    src = json.load(open(os.path.join(HERE, 'assets', 'recitation-sources.json'), encoding='utf-8'))
    s = src[str(a.surah)]
    book = json.load(open(os.path.join(HERE, 'assets', 'backgrounds.json'), encoding='utf-8'))
    clips = {c['id']: c for c in book['clips']}
    used = []
    for cid in [book['surahs'][str(a.surah)]['id']] + book['pools'][book['surahs'][str(a.surah)]['pool']]:
        if cid not in [u['id'] for u in used]:
            used.append({'id': cid, 'type': clips[cid]['type'], 'url': clips[cid]['url']})

    L = []
    L.append('سورة %s (%d) — جزء ٢٩ (تبارك) | أثر' % (s['name_ar'], a.surah))
    L.append('')
    L.append('تلاوة: %s (%s) — %s' % (s['reciter'], s['reciter_en'], s['style']))
    L.append('ترخيص التلاوة: %s' % s['license'])
    L.append('مصدر التلاوة: %s' % s['commons_page'])
    if s['license'] == 'CC BY-SA 4.0':
        L.append('')
        L.append('إسناد (CC BY-SA 4.0): التلاوة للقارئ %s (Aaqib Azeez)، من ويكيميديا كومنز، '
                 'مرخّصة برخصة Creative Commons Attribution-ShareAlike 4.0 — %s . '
                 'هذا الفيديو عمل مشتق منها وموزّع بنفس الرخصة CC BY-SA 4.0.'
                 % (s['reciter'], s['license_url']))
    L.append('')
    L.append('خط المصحف: KFGQPC QPC-V4 (مجمع الملك فهد لطباعة المصحف الشريف)')
    L.append('الترجمة الإنجليزية: Pickthall — alquran.cloud')
    L.append('الخلفيات: Mixkit — %s — %s' % (book['license']['name'], book['license']['url']))
    for u in used:
        L.append('  • %s — %s' % (u['type'], u['url']))
    if a.seconds:
        L.append('')
        L.append('المدة: %d:%02d' % (int(a.seconds) // 60, int(a.seconds) % 60))
    L.append('')
    L.append('الملف: https://pub-262c19b1ff51461c93deaf719339cc86.r2.dev/%s/athar-%03d-%s.mp4'
             % (a.prefix, a.surah, s['slug']))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    open(a.out, 'w', encoding='utf-8').write('\n'.join(L) + '\n')
    print(a.out)


if __name__ == '__main__':
    main()
