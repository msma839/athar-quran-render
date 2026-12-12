#!/usr/bin/env python3
"""Turn the card timings compose writes into a CSV and a readable table.

The JSON from compose (work/surah-NN/card-timings.json) is the record of what
actually happened in the render: where each card starts and ends, when the
recitation for that ayah actually begins, and the offset between the two.
"""
import argparse
import csv
import json
import os


def fmt(v, nd=2):
    return '' if v is None else ('%.*f' % (nd, v))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--json', required=True, help='work/surah-NN/card-timings.json')
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--prefix', default='', help='file name prefix, e.g. surah-078')
    args = ap.parse_args()

    data = json.load(open(args.json, encoding='utf-8'))
    rows = data['cards']
    os.makedirs(args.out_dir, exist_ok=True)
    pre = args.prefix or ('surah-%03d' % data['surah'])

    csv_path = os.path.join(args.out_dir, pre + '-card-timings.csv')
    with open(csv_path, 'w', newline='', encoding='utf-8') as f:
        w = csv.writer(f)
        w.writerow(['order', 'card', 'card_start_s', 'card_end_s', 'card_duration_s',
                    'audio_onset_s', 'offset_s'])
        for r in rows:
            w.writerow([r['order'], r['card'], fmt(r['card_start'], 3), fmt(r['card_end'], 3),
                        fmt(r['card_duration'], 3), fmt(r['audio_onset'], 3), fmt(r['offset'], 3)])

    md_path = os.path.join(args.out_dir, pre + '-card-timings.md')
    with open(md_path, 'w', encoding='utf-8') as f:
        f.write('# توقيت الكروت — سورة %s\n\n' % data['surah'])
        f.write('offset = بداية الكارت − أول صوت للآية. سالب يعني الكارت بيظهر قبل الصوت '
                '(المستهدف %.2f ث)، موجب يعني بعد الصوت.\n\n' % data.get('lead', 0.1))
        f.write('| # | الكارت | بداية الكارت (ث) | نهاية الكارت (ث) | مدة الكارت (ث) | أول صوت (ث) | الفرق (ث) |\n')
        f.write('|---|---|---|---|---|---|---|\n')
        for r in rows:
            f.write('| %d | %s | %s | %s | %s | %s | %s |\n'
                    % (r['order'], r['card'], fmt(r['card_start']), fmt(r['card_end']),
                       fmt(r['card_duration']), fmt(r['audio_onset']), fmt(r['offset'])))
        offs = [r['offset'] for r in rows if r['offset'] is not None]
        if offs:
            offs.sort()
            f.write('\n- كروت: %d\n- الميديان: %.2f ث\n- المدى: %.2f … %.2f ث\n'
                    % (len(rows), offs[len(offs) // 2], offs[0], offs[-1]))
    print('card-timings: %s, %s' % (csv_path, md_path))


if __name__ == '__main__':
    main()
