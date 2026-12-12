#!/usr/bin/env python3
"""Proof sheet: what each ayah card shows, on white paper in black ink.

One line per card, in the order the cards appear in the video (the basmala card
first when the surah has one), each line carrying the ayah number before it and
the printed mushaf line(s) drawn word by word with the same gap the card uses.
No background, no translation, no badge — this is for reading the text itself.
"""
import argparse
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

AR_DIGITS = str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩')
NAMES = {67: 'الملك', 68: 'القلم', 69: 'الحاقة', 70: 'المعارج', 71: 'نوح', 72: 'الجن',
         73: 'المزمل', 74: 'المدثر', 75: 'القيامة', 76: 'الإنسان', 77: 'المرسلات',
         78: 'النبأ', 79: 'النازعات', 80: 'عبس', 81: 'التكوير', 82: 'الانفطار',
         83: 'المطففين', 84: 'الانشقاق', 85: 'البروج', 86: 'الطارق', 87: 'الأعلى',
         88: 'الغاشية', 89: 'الفجر', 90: 'البلد', 91: 'الشمس', 92: 'الليل',
         93: 'الضحى', 94: 'الشرح', 95: 'التين', 96: 'العلق', 97: 'القدر',
         98: 'البينة', 99: 'الزلزلة', 100: 'العاديات', 101: 'القارعة', 102: 'التكاثر',
         103: 'العصر', 104: 'الهمزة', 105: 'الفيل', 106: 'قريش', 107: 'الماعون',
         108: 'الكوثر', 109: 'الكافرون', 110: 'النصر', 111: 'المسد', 112: 'الإخلاص',
         113: 'الفلق', 114: 'الناس'}


def ar(n):
    return str(n).translate(AR_DIGITS)


def page_font(font_dir, page, cache_dir):
    ttf = os.path.join(cache_dir, 'p%d.ttf' % page)
    if os.path.exists(ttf):
        return ttf
    src = os.path.join(font_dir, 'p%d.woff2' % page)
    if not os.path.exists(src):
        sys.exit('proofsheet: mushaf font missing for page %d (%s)' % (page, src))
    from fontTools.ttLib import TTFont
    f = TTFont(src)
    f.flavor = None
    f.save(ttf)
    return ttf


def shared_font(woff2, cache_dir):
    ttf = os.path.join(cache_dir, 'surah_names.ttf')
    if os.path.exists(ttf) and os.path.getmtime(ttf) >= os.path.getmtime(woff2):
        return ttf
    from fontTools.ttLib import TTFont
    f = TTFont(woff2)
    f.flavor = None
    f.save(ttf)
    return ttf


def row_width(words, font, gap):
    return sum(font.getlength(w) for w in words) + gap * max(0, len(words) - 1)


def draw_row(d, words, font, gap, x_right, y):
    """First word of the printed line sits rightmost; the line runs leftwards."""
    x = x_right
    for w in words:
        adv = font.getlength(w)
        d.text((x - adv, y), w, font=font, fill=(0, 0, 0))
        x -= adv + gap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--font-dir', required=True)
    ap.add_argument('--assets', default='assets')
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--per-sheet', type=int, default=10)
    ap.add_argument('--size', type=int, default=120, help='mushaf text size in px')
    ap.add_argument('--width', type=int, default=2400)
    ap.add_argument('--margin', type=int, default=110)
    ap.add_argument('--word-gap', type=float, default=0.08)
    ap.add_argument('--work', default='')
    args = ap.parse_args()

    data = json.load(open(args.data, encoding='utf-8'))
    lines_by_id = {'%d:%d' % (l['page'], l['line']): l for l in data['lines']}
    pages = sorted({l['page'] for l in data['lines']})
    cache = args.work or args.out_dir
    os.makedirs(cache, exist_ok=True)
    fonts = {p: page_font(args.font_dir, p, cache) for p in pages}
    os.makedirs(args.out_dir, exist_ok=True)
    size = args.size
    gap = size * args.word_gap

    # one entry per card, in playing order
    cards = []
    bas = data.get('basmala')
    if bas:
        ttf = shared_font(os.path.join(args.assets, 'fonts', 'surah_names.woff2'), cache)
        cards.append({'num': None, 'kind': 'glyphs', 'ttf': ttf, 'text': bas['text'],
                      'label': 'البسملة'})
    for e in data['ayahs']:
        rows = []
        for frag in e['fragments']:
            line = lines_by_id['%d:%d' % (frag['page'], frag['line'])]
            words = [wd['text'] for wd in line['words'] if wd['ayah'] == e['ayah']]
            if words:
                rows.append((frag['page'], words))
        cards.append({'num': e['ayah'], 'kind': 'words', 'rows': rows})

    row_h = int(size * 1.75)
    block_gap = int(size * 0.85)
    num_size = int(size * 0.62)
    head_size = int(size * 0.5)
    num_font = ImageFont.truetype(os.path.join(args.assets, 'fonts', 'Amiri-Regular.ttf'), num_size)
    head_font = ImageFont.truetype(os.path.join(args.assets, 'fonts', 'Amiri-Regular.ttf'), head_size)
    probe = ImageDraw.Draw(Image.new('RGB', (8, 8)))
    avail = args.width - 2 * args.margin - int(size * 1.4)

    # the basmala glyph is one long calligraphic line: fit it to the same measure
    for c in cards:
        if c['kind'] == 'glyphs':
            f = ImageFont.truetype(c['ttf'], size)
            w = f.getlength(c['text'])
            c['scale'] = min(1.0, avail / w) if w else 1.0

    n = len(cards)
    sheets = max(1, -(-n // args.per_sheet))
    per = -(-n // sheets)
    chunks = [cards[i:i + per] for i in range(0, n, per)]

    sn = data.get('surah') if isinstance(data.get('surah'), int) else 0
    made = []
    for si, sheet in enumerate(chunks):
        first = next((c['num'] for c in sheet if c['num']), 1)
        last = next((c['num'] for c in reversed(sheet) if c['num']), first)
        head = 'سورة %s — الآيات %s–%s' % (NAMES.get(sn, ''), ar(first), ar(last))
        if sheet[0]['num'] is None:
            head = 'سورة %s — البسملة + الآيات %s–%s' % (NAMES.get(sn, ''), ar(first), ar(last))
        h = args.margin + int(head_size * 2.4)
        for c in sheet:
            h += row_h * max(1, len(c.get('rows', [1]))) + block_gap
        h += args.margin
        img = Image.new('RGB', (args.width, h), (255, 255, 255))
        d = ImageDraw.Draw(img)
        d.text((args.width - args.margin, args.margin), head, font=head_font, fill=(70, 70, 70), anchor='ra')
        y = args.margin + int(head_size * 2.4)
        for c in sheet:
            if c['kind'] == 'glyphs':
                f = ImageFont.truetype(c['ttf'], max(8, int(size * c['scale'])))
                w = f.getlength(c['text'])
                nb = probe.textbbox((0, 0), c['label'], font=num_font)
                num_w = nb[2] - nb[0]
                pad = size * 0.35
                x_right = (args.width + w + pad + num_w) / 2
                d.text((x_right - num_w - pad - w, y), c['text'], font=f, fill=(0, 0, 0))
                d.text((x_right, y + (row_h - (nb[3] - nb[1])) / 2 - nb[1]), c['label'],
                       font=num_font, fill=(90, 90, 90), anchor='ra')
                y += row_h + block_gap
                continue
            widths = [row_width(words, ImageFont.truetype(fonts[page], size), gap)
                      for page, words in c['rows']]
            nb = probe.textbbox((0, 0), ar(c['num']), font=num_font)
            num_w = nb[2] - nb[0]
            pad = size * 0.35
            block_w = max(widths) + pad + num_w
            x_right = (args.width + block_w) / 2
            text_right = x_right - num_w - pad
            for ri, (page, words) in enumerate(c['rows']):
                draw_row(d, words, ImageFont.truetype(fonts[page], size), gap, text_right, y + ri * row_h)
            d.text((x_right, y + (row_h - (nb[3] - nb[1])) / 2 - nb[1]), ar(c['num']),
                   font=num_font, fill=(0, 0, 0), anchor='ra')
            y += row_h * len(c['rows']) + block_gap
        path = os.path.join(args.out_dir, 'proof-%03d-%d.png' % (sn, si + 1))
        img.save(path)
        made.append((path, img.size))
    print('proofsheet: %d cards, %d sheets, text %dpx' % (n, len(made), size))
    for p, s in made:
        print('  %s %dx%d' % (p, s[0], s[1]))


if __name__ == '__main__':
    main()
