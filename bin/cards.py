#!/usr/bin/env python3
"""Render one transparent ayah card per ayah — no browser, no Remotion.

The printed-mushaf look comes from the KFGQPC QPC-V4 page fonts that ship with
@tlawat/mushaf-fonts-qpc-v4: every word is a single pre-shaped glyph code, so the
text needs no Arabic shaping, only correct right-to-left order (Pillow's libraqm
handles that).

  python3 bin/cards.py --data work/data.json --size 16x9 --out work/cards \
      --font-dir node_modules/@tlawat/mushaf-fonts-qpc-v4/fonts \
      --assets assets --reciter-label "عبد الباسط عبد الصمد (مرتل)"

Outputs: card-000.png ... card-<n>.png (transparent, full frame) plus scrim.png.
"""
import argparse
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZES = {'16x9': (1920, 1080), '9x16': (1080, 1920)}

# Card design, mirrored from the accepted compositions (Card16 / CardOnly).
DESIGN = {
    '16x9': {
        'mushaf_size': 199,
        'mushaf_max_w': 1640,
        'mushaf_gap': 10,
        'gap_after': 145,
        'tr_size': 46,
        'tr_max_w': 1300,
        'tr_lh': 1.45,
        'gap_after_tr': 44,
        'rec_size': 40,
        'offset_y': 2,
    },
    '9x16': {
        'mushaf_size': 108,
        'mushaf_max_w': 940,
        'mushaf_gap': 8,
        'gap_after': 111,
        'tr_size': 34,
        'tr_max_w': 820,
        'tr_lh': 1.5,
        'gap_after_tr': 45,
        'rec_size': 30,
        'offset_y': -30,
    },
}

MUSHAF_COLOR = (253, 243, 207, 255)
TRANSLATION_COLOR = (255, 255, 255, 232)
RECITER_COLOR = (227, 182, 77, 255)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument('--data', required=True)
    p.add_argument('--size', default='16x9', choices=sorted(SIZES))
    p.add_argument('--out', required=True)
    p.add_argument('--font-dir', required=True)
    p.add_argument('--assets', default='assets')
    p.add_argument('--reciter-label', default='')
    p.add_argument('--mushaf-size', type=int, default=0)
    p.add_argument('--work', default='')
    return p.parse_args()


def page_font(font_dir, page, cache_dir):
    """Convert the page's woff2 to a TTF once, then reuse it."""
    ttf = os.path.join(cache_dir, 'p%d.ttf' % page)
    if os.path.exists(ttf):
        return ttf
    src = os.path.join(font_dir, 'p%d.woff2' % page)
    if not os.path.exists(src):
        sys.exit('cards: mushaf font missing for page %d (%s)' % (page, src))
    from fontTools.ttLib import TTFont

    f = TTFont(src)
    f.flavor = None
    f.save(ttf)
    return ttf


def wrap(draw, text, font, max_w):
    words = text.split()
    lines, cur = [], ''
    for w in words:
        trial = (cur + ' ' + w).strip()
        if not cur or draw.textlength(trial, font=font) <= max_w:
            cur = trial
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def line_box(draw, text, font):
    b = draw.textbbox((0, 0), text, font=font)
    return b[2] - b[0], b[3] - b[1], b


def gradient(size, stops):
    """Vertical gradient overlay, stops = [(pos 0..1, rgba)]."""
    w, h = size
    img = Image.new('RGBA', (1, h))
    px = img.load()
    for y in range(h):
        t = y / max(1, h - 1)
        for i in range(len(stops) - 1):
            p0, c0 = stops[i]
            p1, c1 = stops[i + 1]
            if p0 <= t <= p1:
                f = 0 if p1 == p0 else (t - p0) / (p1 - p0)
                px[0, y] = tuple(round(c0[j] + (c1[j] - c0[j]) * f) for j in range(4))
                break
        else:
            px[0, y] = stops[-1][1]
    return img.resize((w, h), Image.BILINEAR)


def draw_element(base, shadow, text, font, cx, top, fill, blur, offset):
    """Draw one line of text with a soft drop shadow; returns the ink height."""
    tmp = Image.new('RGBA', base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    w, h, b = line_box(d, text, font)
    x = cx - w / 2 - b[0]
    y = top - b[1]
    d.text((x, y), text, font=font, fill=(0, 0, 0, 255))
    shadow.alpha_composite(tmp.filter(ImageFilter.GaussianBlur(blur)), (0, offset))
    d2 = ImageDraw.Draw(base)
    d2.text((x, y), text, font=font, fill=fill)
    return h


def render_card(entry, lines_by_id, args, size_key, fonts, out_path):
    w, h = SIZES[size_key]
    cfg = DESIGN[size_key]
    base = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    shadow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    probe = ImageDraw.Draw(base)

    mushaf_base = args.mushaf_size or cfg['mushaf_size']

    # --- printed mushaf line(s): one fragment per printed line the ayah touches
    frags = []
    for frag in entry['fragments']:
        key = '%d:%d' % (frag['page'], frag['line'])
        line = lines_by_id[key]
        glyphs = ''.join(wd['text'] for wd in line['words'] if wd['ayah'] == entry['ayah'])
        if glyphs:
            frags.append((frag['page'], glyphs))

    # one font size for the whole ayah, small enough that every line fits
    size = mushaf_base
    for page, glyphs in frags:
        f = ImageFont.truetype(fonts[page], mushaf_base)
        wd = probe.textlength(glyphs, font=f)
        if wd > cfg['mushaf_max_w']:
            size = min(size, int(mushaf_base * cfg['mushaf_max_w'] / wd))

    mushaf_blocks = []
    for page, glyphs in frags:
        f = ImageFont.truetype(fonts[page], size)
        wd, ht, _ = line_box(probe, glyphs, f)
        mushaf_blocks.append((glyphs, f, wd, ht))

    tr_font = ImageFont.truetype(os.path.join(args.assets, 'fonts', 'DejaVuSerif.ttf'), cfg['tr_size'])
    tr_lines = wrap(probe, entry['translation'], tr_font, cfg['tr_max_w'])
    tr_line_h = int(cfg['tr_size'] * cfg['tr_lh'])
    rec_font = None
    rec_h = 0
    if args.reciter_label:
        rec_font = ImageFont.truetype(
            os.path.join(args.assets, 'fonts', 'Amiri-Regular.ttf'), cfg['rec_size'])
        _, rec_h, _ = line_box(probe, args.reciter_label, rec_font)

    total = sum(b[3] for b in mushaf_blocks) + cfg['mushaf_gap'] * max(0, len(mushaf_blocks) - 1)
    total += cfg['gap_after'] + tr_line_h * len(tr_lines)
    if rec_font:
        total += cfg['gap_after_tr'] + rec_h

    y = (h - total) / 2 + cfg['offset_y']
    cx = w / 2

    for glyphs, f, wd, ht in mushaf_blocks:
        draw_element(base, shadow, glyphs, f, cx, y, MUSHAF_COLOR, blur=16, offset=6)
        y += ht + cfg['mushaf_gap']
    y += cfg['gap_after'] - cfg['mushaf_gap']

    for tl in tr_lines:
        draw_element(base, shadow, tl, tr_font, cx, y, TRANSLATION_COLOR, blur=9, offset=3)
        y += tr_line_h

    if rec_font:
        y += cfg['gap_after_tr']
        draw_element(base, shadow, args.reciter_label, rec_font, cx, y, RECITER_COLOR, blur=8, offset=3)

    base.alpha_composite(shadow)
    base.save(out_path)


def main():
    args = parse_args()
    data = json.load(open(args.data, encoding='utf-8'))
    os.makedirs(args.out, exist_ok=True)
    cache_dir = os.path.join(args.work or args.out, 'fonts')
    os.makedirs(cache_dir, exist_ok=True)

    lines_by_id = {'%d:%d' % (l['page'], l['line']): l for l in data['lines']}
    pages = sorted({l['page'] for l in data['lines']})
    fonts = {p: page_font(args.font_dir, p, cache_dir) for p in pages}

    for i, entry in enumerate(data['ayahs']):
        render_card(entry, lines_by_id, args, args.size, fonts,
                    os.path.join(args.out, 'card-%03d.png' % i))

    # background scrim: same stops the accepted compositions used
    stops = [(0.0, (3, 6, 16, 150)), (0.30, (3, 6, 16, 80)),
             (0.55, (3, 6, 16, 122)), (1.0, (3, 6, 16, 190))]
    gradient(SIZES[args.size], stops).save(os.path.join(args.out, 'scrim.png'))
    print('cards: %d cards -> %s (%s)' % (len(data['ayahs']), args.out, args.size))


if __name__ == '__main__':
    main()
