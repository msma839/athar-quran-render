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


def draw_row(d, words, font, gap, x_right, y, img=None, colour=False):
    """First word of the printed line sits rightmost; the line runs leftwards."""
    x = x_right
    for w in words:
        adv = font.getlength(w)
        if colour:
            # a COLR font carries its own colours; a fill would flatten them
            m, off = font.getmask2(w, mode='RGBA')
            layer = Image.Image()._new(m).convert('RGBA')
            img.alpha_composite(layer, (int(x - adv + off[0]), int(y + off[1])))
        else:
            d.text((x - adv, y), w, font=font, fill=(0, 0, 0))
        x -= adv + gap


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--font-dir', default='',
                    help='QPC page fonts; with --tajweed the colour (COLR) page fonts')
    ap.add_argument('--tajweed', action='store_true',
                    help='use the KFGQPC V4 colour page fonts (COLR/CPAL tajweed marks)')
    ap.add_argument('--limit', type=int, default=0, help='only the first N cards')
    ap.add_argument('--assets', default='assets')
    ap.add_argument('--out-dir', required=True)
    ap.add_argument('--per-sheet', type=int, default=10)
    ap.add_argument('--bg', default='white', choices=['white', 'transparent'],
                    help='white paper, or an alpha layer with black text only')
    ap.add_argument('--mode', default='sheets', choices=['sheets', 'single', 'cards'],
                    help='sheets: a few pages; single: every card in one image; '
                         'cards: one cropped PNG per card')
    ap.add_argument('--size', type=int, default=120, help='mushaf text size in px')
    ap.add_argument('--width', type=int, default=2400)
    ap.add_argument('--margin', type=int, default=110)
    ap.add_argument('--word-gap', type=float, default=0.08)
    ap.add_argument('--work', default='')
    args = ap.parse_args()

    if args.tajweed and not args.font_dir:
        args.font_dir = 'node_modules/@tlawat/mushaf-fonts-qpc-v4-tajweed/fonts'
    if not args.font_dir:
        sys.exit('proofsheet: --font-dir is required (or pass --tajweed)')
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
    BG = (255, 255, 255, 255) if args.bg == 'white' else (0, 0, 0, 0)
    # a COLR font is composited through alpha, so colour work always runs on RGBA
    MODE = 'RGB' if (args.bg == 'white' and not args.tajweed) else 'RGBA'

    def save_img(im, path):
        if args.bg == 'white' and im.mode == 'RGBA':
            im = im.convert('RGB')
        im.save(path)
    avail = args.width - 2 * args.margin - int(size * 1.4)

    # the basmala glyph is one long calligraphic line: fit it to the same measure
    for c in cards:
        if c['kind'] == 'glyphs':
            f = ImageFont.truetype(c['ttf'], size)
            w = f.getlength(c['text'])
            c['scale'] = min(1.0, avail / w) if w else 1.0

    if args.limit:
        cards = cards[:args.limit]
    n = len(cards)
    sn = data.get('surah') if isinstance(data.get('surah'), int) else 0
    made = []

    def block_height(c):
        return row_h * max(1, len(c.get('rows', [1])))

    colour = args.tajweed

    def draw_card(d, c, y, centre_x, with_number=True, label_grey=(90, 90, 90), img=None):
        """Draw one card centred on centre_x; returns the y after it."""
        if c['kind'] == 'glyphs':
            f = ImageFont.truetype(c['ttf'], max(8, int(size * c['scale'])))
            w = f.getlength(c['text'])
            if with_number:
                nb = probe.textbbox((0, 0), c['label'], font=num_font)
                num_w = nb[2] - nb[0]
                pad = size * 0.35
                x_right = centre_x + (w + pad + num_w) / 2
                d.text((x_right - num_w - pad - w, y), c['text'], font=f, fill=(0, 0, 0))
                d.text((x_right, y + (row_h - (nb[3] - nb[1])) / 2 - nb[1]), c['label'],
                       font=num_font, fill=label_grey, anchor='ra')
            else:
                d.text((centre_x - w / 2, y), c['text'], font=f, fill=(0, 0, 0))
            return y + row_h + block_gap
        widths = [row_width(words, ImageFont.truetype(fonts[page], size), gap)
                  for page, words in c['rows']]
        nb = probe.textbbox((0, 0), ar(c['num']), font=num_font)
        num_w = nb[2] - nb[0] if with_number else 0
        pad = size * 0.35 if with_number else 0
        block_w = max(widths) + (pad + num_w if with_number else 0)
        x_right = centre_x + block_w / 2
        text_right = x_right - num_w - pad
        for ri, (page, words) in enumerate(c['rows']):
            draw_row(d, words, ImageFont.truetype(fonts[page], size), gap, text_right,
                     y + ri * row_h, img=img, colour=colour)
        if with_number:
            d.text((x_right, y + (row_h - (nb[3] - nb[1])) / 2 - nb[1]), ar(c['num']),
                   font=num_font, fill=(0, 0, 0), anchor='ra')
        return y + block_height(c) + block_gap

    if args.mode == 'cards':
        out = os.path.join(args.out_dir, 'cards')
        os.makedirs(out, exist_ok=True)
        for order, c in enumerate(cards, 1):
            if c['kind'] == 'glyphs':
                f = ImageFont.truetype(c['ttf'], max(8, int(size * c['scale'])))
                w = int(f.getlength(c['text'])) + 2 * int(size * 0.4)
            else:
                f = None
                w = int(max(row_width(words, ImageFont.truetype(fonts[page], size), gap)
                            for page, words in c['rows'])) + 2 * int(size * 0.4)
            h = block_height(c) + 2 * int(size * 0.4)
            img = Image.new('RGBA', (max(w, 10), max(h, 10)), (0, 0, 0, 0))
            d = ImageDraw.Draw(img)
            draw_card(d, c, int(size * 0.4), img.width / 2, with_number=False, img=img)
            bb = img.getbbox()
            if bb:
                pad = int(size * 0.12)
                img = img.crop((max(0, bb[0] - pad), max(0, bb[1] - pad),
                                min(img.width, bb[2] + pad), min(img.height, bb[3] + pad)))
            name = 'basmala' if c['num'] is None else 'ayah-%03d' % c['num']
            path = os.path.join(out, '%02d-%s.png' % (order, name))
            save_img(img, path)
            made.append((path, img.size))
        print('proofsheet: %d card layers, text %dpx -> %s' % (len(made), size, out))
        return

    if args.mode == 'single':
        h = 2 * args.margin + sum(block_height(c) + block_gap for c in cards)
        img = Image.new(MODE, (args.width, h), BG)
        d = ImageDraw.Draw(img)
        y = args.margin
        for c in cards:
            y = draw_card(d, c, y, args.width / 2, with_number=False, img=img)
        path = os.path.join(args.out_dir, 'proof-%03d-all%s.png'
                            % (sn, '-alpha' if args.bg == 'transparent' else ''))
        save_img(img, path)
        made.append((path, img.size))
        print('proofsheet: %d cards in one image, text %dpx' % (len(cards), size))
        for p, sz in made:
            print('  %s %dx%d' % (p, sz[0], sz[1]))
        return

    sheets = max(1, -(-n // args.per_sheet))
    per = -(-n // sheets)
    chunks = [cards[i:i + per] for i in range(0, n, per)]
    for si, sheet in enumerate(chunks):
        first = next((c['num'] for c in sheet if c['num']), 1)
        last = next((c['num'] for c in reversed(sheet) if c['num']), first)
        head = 'سورة %s — الآيات %s–%s' % (NAMES.get(sn, ''), ar(first), ar(last))
        if sheet[0]['num'] is None:
            head = 'سورة %s — البسملة + الآيات %s–%s' % (NAMES.get(sn, ''), ar(first), ar(last))
        h = args.margin + int(head_size * 2.4)
        for c in sheet:
            h += block_height(c) + block_gap
        h += args.margin
        img = Image.new(MODE, (args.width, h), BG)
        d = ImageDraw.Draw(img)
        d.text((args.width - args.margin, args.margin), head, font=head_font, fill=(70, 70, 70), anchor='ra')
        y = args.margin + int(head_size * 2.4)
        for c in sheet:
            y = draw_card(d, c, y, args.width / 2, with_number=True, img=img)
        path = os.path.join(args.out_dir, 'proof-%03d-%d%s.png'
                            % (sn, si + 1, '-alpha' if args.bg == 'transparent' else ''))
        save_img(img, path)
        made.append((path, img.size))
    print('proofsheet: %d cards, %d sheets, text %dpx' % (n, len(made), size))
    for p, sz in made:
        print('  %s %dx%d' % (p, sz[0], sz[1]))


if __name__ == '__main__':
    main()
