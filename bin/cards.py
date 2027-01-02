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

MAX_LINES = 3  # the most mushaf lines of Arabic a single frame may carry
OUTLINES = {'dark': (0, 0, 0, 165), 'cream': (250, 246, 236, 180)}
MUSHAF_COLOR = (253, 243, 207, 255)
TRANSLATION_COLOR = (255, 255, 255, 232)
RECITER_COLOR = (255, 219, 140, 255)


def parse_args():
    p = argparse.ArgumentParser()
    p.add_argument('--data', required=True)
    p.add_argument('--size', default='16x9', choices=sorted(SIZES))
    p.add_argument('--out', required=True)
    p.add_argument('--font-dir', required=True)
    p.add_argument('--assets', default='assets')
    p.add_argument('--reciter-label', default='')
    p.add_argument('--panel', default='on', choices=['on', 'off'],
                   help='soft dark panel behind the text instead of a full-frame scrim')
    p.add_argument('--panel-alpha', type=int, default=120,
                   help='panel opacity 0-255 (140 is about 55%%)')
    p.add_argument('--outline', default='dark', choices=['none', 'dark', 'cream'],
                   help='a thin fixed-colour outline on the letters: dark (near-black), '
                        'cream, or none')
    p.add_argument('--outline-width', type=int, default=7,
                   help='outline thickness in pixels at 1080p (odd, 3-9)')
    p.add_argument('--split-ayahs', default='',
                   help='comma-separated ayah numbers to split across frames when one '
                        'card cannot hold them readably: writes card-Na.png / card-Nb.png '
                        'and splits.json (the translation is split with the text)')
    p.add_argument('--fit', default='keep', choices=['drop', 'keep'],
                   help="a card taller than the frame: 'drop' gives up the translation "
                        "first (default), 'keep' shrinks the mushaf line to keep it")
    p.add_argument('--panel-blur', type=int, default=70,
                   help='how soft the panel edges are, in pixels')
    p.add_argument('--panel-pad', type=int, default=40,
                   help='extra padding around the text block (0 = from the design)')
    p.add_argument('--surah-names-font', default='assets/fonts/surah_names.woff2',
                   help='QUL surah-name font (the basmala glyph lives in it)')
    p.add_argument('--mushaf-size', type=int, default=0)
    p.add_argument('--tajweed-palette', type=int, default=1,
                   help='CPAL palette for the colour fonts: 0 = black ink for white '
                        'paper, 1 = light ink for a dark screen (default 1)')
    p.add_argument('--plain-font-dir', default='node_modules/@tlawat/mushaf-fonts-qpc-v4/fonts',
                   help='the flat page fonts; with --tajweed they draw the letter bodies '
                        'under the colour layers, which FreeType sometimes drops')
    p.add_argument('--tajweed', action='store_true',
                   help='draw the mushaf lines from the KFGQPC V4 colour page fonts '
                        '(COLR/CPAL tajweed marks) instead of one flat colour')
    p.add_argument('--word-gap', type=float, default=0.08,
                   help='space between words as a fraction of the font size')
    p.add_argument('--work', default='')
    return p.parse_args()


def page_font(font_dir, page, cache_dir, tag='', palette=None):
    """Convert the page's woff2 to a TTF once, then reuse it.

    The colour page fonts carry six CPAL palettes: 0 is the printed-page one
    (black ink, meant for white paper), 1 is the light-ink one for dark screens.
    FreeType always paints palette 0, so when a different palette is asked for
    it is moved to the front before the font is written out.
    """
    ttf = os.path.join(cache_dir, 'p%d%s.ttf' % (page, tag))
    if os.path.exists(ttf):
        return ttf
    src = os.path.join(font_dir, 'p%d.woff2' % page)
    if not os.path.exists(src):
        sys.exit('cards: mushaf font missing for page %d (%s)' % (page, src))
    from fontTools.ttLib import TTFont

    f = TTFont(src)
    f.flavor = None
    if palette and 'CPAL' in f:
        cpal = f['CPAL']
        pals = cpal.palettes
        if 0 <= palette < len(pals):
            cpal.palettes = [pals[palette]] + [q for i, q in enumerate(pals) if i != palette]
    f.save(ttf)
    return ttf


ALIGN_TOL = 0.03
# words a frame may not end on: they belong to the next frame's phrase
CONNECTORS = {'and', 'or', 'of', 'the', 'a', 'an', 'to', 'for', 'with', 'but', 'unto',
              'in', 'on', 'by', 'from', 'as', 'that', 'which', 'who', 'whom'}  # a frame's English may sit at most 3% of the ayah off its Arabic


def aligned_cut(words, share, tol=ALIGN_TOL):
    """Cut the translation where the Arabic share says, nudged a word or two to a
    sentence or clause end.

    The frame boundary belongs to the Arabic: the English of a frame must reach
    the same point of the ayah, so the cut is the proportional word position and
    the nudge is small. An earlier version searched a wide window for a comma and
    let the English fall a whole clause behind the Arabic.
    """
    n = len(words)
    if n < 2:
        return max(1, n)
    target = share * n
    plain = max(1, min(n - 1, int(round(target))))
    window = max(1, min(3, int(round(0.02 * n)) or 1))
    best = None
    for i in range(max(0, plain - window - 1), min(n - 1, plain + window)):
        w = words[i].rstrip()
        if not w:
            continue
        if w[-1] in '.?!;:':
            bonus = 0
        elif w[-1] in ',،':
            bonus = 0.4
        else:
            continue
        d = abs((i + 1) - target) + bonus
        if best is None or d < best[0]:
            best = (d, i + 1)
    return best[1] if best else plain


def aligned_cut_near(words, share):
    """The translation cut for a split frame, kept on the Arabic's point.

    `aligned_cut` nudges the cut to a sentence or clause end, which can leave
    the English a whole clause behind the Arabic. When that nudge costs more
    than ALIGN_TOL of the ayah, the nearest word inside the tolerance wins
    instead — a mid-phrase cut shows the right part of the translation, a
    clause-end cut that is 5% late shows the wrong one. A connector is never
    a cut point either way.
    """
    n = len(words)
    if n < 2:
        return max(1, n)
    best = aligned_cut(words, share)
    if abs(best / float(n) - share) <= ALIGN_TOL:
        return best
    target = share * n
    lo = max(1, int(target - ALIGN_TOL * n) - 1)
    hi = min(n - 1, int(target + ALIGN_TOL * n) + 1)
    cands = []
    for i in range(lo, hi + 1):
        w = words[i - 1].rstrip()
        if not w or w.strip('.,;:!?').lower() in CONNECTORS:
            continue
        diff = abs(i / float(n) - share)
        if diff > ALIGN_TOL:
            continue
        if w[-1] in '.?!;:':
            rank = 0
        elif w[-1] in ',،':
            rank = 1
        else:
            rank = 2
        cands.append((rank, diff, i))
    if cands:
        cands.sort()
        return cands[0][2]
    return best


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



def word_line_image(words, font, fill, gap, colour=False, kinds=None, body_font=None):
    """One mushaf line drawn word by word, right to left, with a real gap.

    The QPC-V4 word glyphs carry an advance that is equal to (often a little
    narrower than) their ink, so joining them into one string butts every word
    against the next — measured overlap up to 83px on surah 78. The printed page
    places each word at its own x; here each word gets its own position plus an
    explicit gap, in the printed order.
    """
    probe = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
    items = []
    for w in words:
        bb = probe.textbbox((0, 0), w, font=font)
        items.append((w, font.getlength(w), bb))
    if not items:
        return None, 0
    # An ink box can have a very large negative bearing (e.g. the
    # rahman glyph on page 1). Use each *positioned* box, not an
    # unpositioned minimum bearing or just the sum of advances.
    import math
    positions = []
    cursor = 0.0
    for i in reversed(range(len(items))):
        word, adv, bb = items[i]
        pos = cursor
        boxes = [bb]
        if body_font is not None:
            boxes.append(body_font.getbbox(word))
        positions.extend((pos + b[0], b[1], pos + b[2], b[3]) for b in boxes)
        cursor += adv + gap
    left = math.floor(min(b[0] for b in positions))
    right = math.ceil(max(b[2] for b in positions))
    top = min(b[1] for b in positions)
    bot = max(b[3] for b in positions)
    pad = 20
    img = Image.new('RGBA', (right - left + 2 * pad + 2,
                             bot - top + 2 * pad + 2))
    d = ImageDraw.Draw(img)
    x = float(pad - left)
    for i in reversed(range(len(items))):
        w, adv, _bb = items[i]
        # the ayah-end medallion keeps the flat ink colour: its own palette fill
        # is dark, which would swallow the number inside it on a dark frame.
        use_colour = colour and (kinds is None or kinds[i] == 'word')
        if use_colour:
            # a COLR font carries its own colours (tajweed marks); a fill would
            # flatten every layer to one colour, so composite the glyph's own
            # RGBA mask instead of drawing it.
            #
            # The KFGQPC colour fonts put the letter body in a COLR layer of its
            # own, and FreeType drops some of those layers: surah 68:1 loses the
            # whole body of «ن» and keeps only its mark. So the plain (non-COLR)
            # page font draws the same word underneath first: where the colour
            # mask has ink it covers the outline, and where a layer went missing
            # the letter is still there.
            m, off = font.getmask2(w, mode='RGBA')
            keep = True
            if body_font is not None:
                pm, _poff = body_font.getmask2(w, mode='L')
                # the colour font can lose a layer that carries the letter body
                # (68:1 keeps the mark and drops the whole body of «ن»). When the
                # colour mask comes back shorter than the flat one a layer is
                # missing, so draw the flat word: the printed shape, not a word
                # with a hole in it.
                if pm is not None and m.size[1] < 0.9 * pm.size[1]:
                    keep = False
                    d.text((x, 20 - top), w, font=body_font, fill=fill)
            if keep:
                layer = Image.Image()._new(m).convert('RGBA')
                img.alpha_composite(layer, (int(x + off[0]), int(20 - top + off[1])))
        else:
            d.text((x, 20 - top), w, font=font, fill=fill)
        x += adv + gap
    # Centre the visible glyphs, not the font advance or transparent
    # padding. Retain margins for the outline and shadow.
    bbox = img.getchannel('A').getbbox()
    if bbox is None:
        raise ValueError("mushaf line has no visible ink")
    if bbox[0] < 2 or bbox[1] < 2 or bbox[2] > img.width - 2 or bbox[3] > img.height - 2:
        raise ValueError("mushaf glyph exceeds its measured canvas")
    cropped = img.crop(bbox)
    result = Image.new('RGBA', (cropped.width + 2 * pad, cropped.height + 2 * pad))
    result.alpha_composite(cropped, (pad, pad))
    return result, cropped.height


def draw_word_line(base, shadow, words, font, cx, top, fill, gap, blur, offset, colour=False,
                   kinds=None, body_font=None, outline=None, outline_width=5):
    """Draw a word-by-word mushaf line centred on cx, with the usual drop shadow."""
    img, h = word_line_image(words, font, fill, gap, colour=colour, kinds=kinds,
                             body_font=body_font)
    if img is None:
        return 0
    x = int(round(cx - img.width / 2.0))
    y = int(round(top)) - 20
    if x < 0 or x + img.width > base.width or y < 0 or y + img.height > base.height:
        raise ValueError("mushaf line would exceed the visible card")
    black = Image.new('RGBA', img.size, (0, 0, 0, 0))
    black.putalpha(img.split()[-1])
    layer = Image.new('RGBA', base.size, (0, 0, 0, 0))
    layer.alpha_composite(black, (max(0, x), max(0, y + offset)))
    shadow.alpha_composite(layer.filter(ImageFilter.GaussianBlur(blur)))
    tight = Image.new('RGBA', base.size, (0, 0, 0, 0))
    tight.alpha_composite(black, (max(0, x), max(0, y)))
    base.alpha_composite(tight.filter(ImageFilter.GaussianBlur(3)))
    if outline:
        w = outline_width if outline_width % 2 else outline_width + 1
        a = img.split()[-1]
        if w >= 3:
            a = a.filter(ImageFilter.MaxFilter(min(9, w)))
        col = Image.new('RGBA', img.size, outline)
        col.putalpha(a)
        ol = Image.new('RGBA', base.size, (0, 0, 0, 0))
        ol.alpha_composite(col, (max(0, x), max(0, y)))
        base.alpha_composite(ol)
    base.alpha_composite(img, (max(0, x), max(0, y)))
    return h


def draw_element(base, shadow, text, font, cx, top, fill, blur, offset, stroke=0, stroke_col=None):
    """Draw one line of text with a soft drop shadow; returns the ink height."""
    tmp = Image.new('RGBA', base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(tmp)
    w, h, b = line_box(d, text, font)
    x = cx - w / 2 - b[0]
    y = top - b[1]
    d.text((x, y), text, font=font, fill=(0, 0, 0, 255))
    shadow.alpha_composite(tmp.filter(ImageFilter.GaussianBlur(blur)), (0, offset))
    base.alpha_composite(tmp.filter(ImageFilter.GaussianBlur(2)))
    d2 = ImageDraw.Draw(base)
    d2.text((x, y), text, font=font, fill=fill, stroke_width=stroke, stroke_fill=stroke_col)
    return h


def shared_font(woff2, cache_dir):
    """Convert QUL's surah-name woff2 to a TTF once, then reuse it."""
    if not os.path.exists(woff2):
        sys.exit('cards: shared font missing (%s)' % woff2)
    ttf = os.path.join(cache_dir, 'surah_names.ttf')
    if os.path.exists(ttf) and os.path.getmtime(ttf) >= os.path.getmtime(woff2):
        return ttf
    from fontTools.ttLib import TTFont

    f = TTFont(woff2)
    f.flavor = None
    f.save(ttf)
    return ttf


def draw_panel(canvas, box, alpha, blur):
    """A soft-edged dark panel behind the text: no hard edge, no full-frame dim."""
    x0, y0, x1, y1 = [int(v) for v in box]
    layer = Image.new('RGBA', canvas.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.rounded_rectangle([x0, y0, x1, y1], radius=int(min(x1 - x0, y1 - y0) * 0.18),
                        fill=(6, 10, 22, alpha))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    canvas.alpha_composite(layer)


def render_basmala_card(basmala, args, size_key, out_path):
    """The basmala on its own: printed glyph, no translation, reciter line below."""
    w, h = SIZES[size_key]
    cfg = DESIGN[size_key]
    base = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    shadow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    probe = ImageDraw.Draw(base)

    cache_dir = os.path.join(args.work or args.out, 'fonts')
    if basmala.get('page'):
        # the mushaf prints the basmala on page 1 line 2: same page font, same
        # spacing and same measure as every ayah line.
        ttf = page_font(args.font_dir, int(basmala['page']), cache_dir)
    else:
        ttf = shared_font(args.surah_names_font, cache_dir)
    mushaf_base = args.mushaf_size or cfg['mushaf_size']
    size = mushaf_base
    f = ImageFont.truetype(ttf, mushaf_base)
    wd, ht, _ = line_box(probe, basmala['text'], f)
    while wd > cfg['mushaf_max_w']:
        size = min(size - 1, int(size * cfg['mushaf_max_w'] / wd))
        if size < 12:
            raise ValueError("basmala cannot fit safely")
        f = ImageFont.truetype(ttf, size)
        wd, ht, _ = line_box(probe, basmala['text'], f)

    rec_font = None
    rec_h = 0
    if args.reciter_label:
        rec_font = ImageFont.truetype(
            os.path.join(args.assets, 'fonts', 'Amiri-Regular.ttf'), cfg['rec_size'])
        _, rec_h, _ = line_box(probe, args.reciter_label, rec_font)

    total = ht
    if rec_font:
        total += cfg['gap_after_tr'] + rec_h
    y = (h - total) / 2 + cfg['offset_y']
    cx = w / 2

    if args.panel == 'on':
        pad = args.panel_pad or int(cfg['tr_size'] * 1.6)
        draw_panel(base, (cx - wd / 2 - pad, y - pad, cx + wd / 2 + pad, y + total + pad),
                   args.panel_alpha, args.panel_blur)

    draw_element(base, shadow, basmala['text'], f, cx, y, MUSHAF_COLOR, blur=16, offset=6)
    y += ht
    if rec_font:
        y += cfg['gap_after_tr']
        draw_element(base, shadow, args.reciter_label, rec_font, cx, y, RECITER_COLOR, blur=8, offset=3,
                     stroke=2, stroke_col=(0, 0, 0, 190))

    base.alpha_composite(shadow)
    base.save(out_path)


def ink_bands(img, gap=12, min_h=6):
    """Vertical bands of bright ink in a card (same rule verify.py uses)."""
    import numpy as np

    arr = np.array(img.convert('RGBA'))
    ink = (arr[:, :, 3] > 150) & (arr[:, :, :3].max(axis=2) > 140)
    rows = ink.sum(1)
    segs, inside = [], False
    for y, v in enumerate(rows):
        if v > 0 and not inside:
            start, inside = y, True
        elif v == 0 and inside:
            segs.append((start, y - 1)); inside = False
    if inside:
        segs.append((start, len(rows) - 1))
    merged = []
    for a, b in segs:
        if merged and a - merged[-1][1] <= gap:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    return [m for m in merged if m[1] - m[0] > min_h]


def align_basmala_to_ayah(basmala_path, ayah_path):
    """Put the basmala on the line the ayah cards set their mushaf line on, so the
    picture does not jump when ayah 1 comes in."""
    b = Image.open(basmala_path)
    a = Image.open(ayah_path)
    ba, bb = ink_bands(a), ink_bands(b)
    if not ba or not bb:
        return 0
    target = (ba[0][0] + ba[0][1]) / 2.0
    cur = (bb[0][0] + bb[0][1]) / 2.0
    dy = int(round(target - cur))
    if dy:
        canvas = Image.new('RGBA', b.size, (0, 0, 0, 0))
        canvas.paste(b, (0, dy), b)
        canvas.save(basmala_path)
    return dy


def sentence_cut(words, share):
    """Cut the translation at a sentence end near the text's share, not mid-sentence."""
    n = len(words)
    if n < 2:
        return max(1, n)
    target = share * n
    best = None
    for i, w in enumerate(words):
        if i + 1 < n and w.rstrip() and w.rstrip()[-1] in '.?!;:':
            d = abs((i + 1) - target)
            if best is None or d < best[0]:
                best = (d, i + 1)
    if best and best[0] <= max(2.0, 0.18 * n):
        return best[1]
    return max(1, min(n - 1, int(round(target))))


def render_card(entry, lines_by_id, args, size_key, fonts, out_path):
    w, h = SIZES[size_key]
    cfg = DESIGN[size_key]
    base = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    shadow = Image.new('RGBA', (w, h), (0, 0, 0, 0))
    probe = ImageDraw.Draw(base)

    mushaf_base = args.mushaf_size or cfg['mushaf_size']
    gap_ratio = args.word_gap

    # --- printed mushaf line(s): one fragment per printed line the ayah touches
    frags = []
    for frag in entry['fragments']:
        key = '%d:%d' % (frag['page'], frag['line'])
        line = lines_by_id[key]
        wds = [wd for wd in line['words'] if wd['ayah'] == entry['ayah']]
        if wds:
            frags.append((frag['page'], [wd['text'] for wd in wds],
                          [wd.get('kind', 'word') for wd in wds]))

    def build(scale, show_tr=True):
        size = int(round(mushaf_base * scale))
        def measure(page, words, kinds, size):
            f = ImageFont.truetype(fonts[page], size)
            gap = size * gap_ratio
            bf = None
            if args.tajweed:
                _cdir = os.path.join(args.work or args.out, 'fonts')
                bf = ImageFont.truetype(
                    page_font(args.plain_font_dir, page, _cdir, '-plain'), size)
            img, ht = word_line_image(words, f, MUSHAF_COLOR, gap,
                                      colour=args.tajweed, kinds=kinds, body_font=bf)
            return (words, f, img.width - 40, ht, gap, kinds, bf)
        # Measure real ink in the exact rendering mode. Scale every line
        # consistently and remeasure after rounding (fonts aren't linear).
        while True:
            blocks = [measure(page, words, kinds, size) for page, words, kinds in frags]
            widest = max((b[2] for b in blocks), default=0)
            if widest <= cfg['mushaf_max_w']:
                break
            new_size = min(size - 1, int(size * cfg['mushaf_max_w'] / widest))
            if new_size < 12:
                raise ValueError("mushaf line cannot fit safely")
            size = new_size
        tr_size = max(12, int(round(cfg['tr_size'] * scale)))
        tr_font = ImageFont.truetype(os.path.join(args.assets, 'fonts', 'DejaVuSerif.ttf'), tr_size)
        tr_lines = wrap(probe, entry['translation'], tr_font, cfg['tr_max_w']) if show_tr else []
        tr_line_h = int(tr_size * cfg['tr_lh'])
        rec_font, rec_h = None, 0
        if args.reciter_label:
            rec_font = ImageFont.truetype(
                os.path.join(args.assets, 'fonts', 'Amiri-Regular.ttf'),
                max(12, int(round(cfg['rec_size'] * scale))))
            _, rec_h, _ = line_box(probe, args.reciter_label, rec_font)
        mg = int(cfg['mushaf_gap'] * scale)
        ga = int(cfg['gap_after'] * scale)
        gat = int(cfg['gap_after_tr'] * scale)
        t = sum(x[3] for x in blocks) + mg * max(0, len(blocks) - 1)
        if tr_lines:
            t += ga + tr_line_h * len(tr_lines)
        if rec_font:
            t += gat + rec_h
        return blocks, tr_font, tr_lines, tr_line_h, rec_font, rec_h, t, mg, ga, gat

    (mushaf_blocks, tr_font, tr_lines, tr_line_h, rec_font, rec_h, total,
     mg, ga, gat) = build(1.0)
    # A very long ayah (seven printed lines plus a paragraph of translation) is
    # taller than the frame, and its translation used to be clipped at the
    # bottom. Give up the translation on that one card first — the printed
    # mushaf line is the Quran and has to stay whole — then shrink the mushaf
    # line only if it still does not fit.
    limit = h - int(h * 0.06)
    scale = 1.0
    if total > limit and args.fit == 'keep':
        while total > limit and scale > 0.38:
            scale = max(0.38, min(scale * 0.94, limit / float(total)))
            (mushaf_blocks, tr_font, tr_lines, tr_line_h, rec_font, rec_h, total,
             mg, ga, gat) = build(scale, True)
        if total <= limit:
            print('cards: ayah %s — mushaf line scaled to %.2f to keep the translation'
                  % (entry['ayah'], scale))
    if total > limit:
        (mushaf_blocks, tr_font, tr_lines, tr_line_h, rec_font, rec_h, total,
         mg, ga, gat) = build(scale, False)
        print('cards: ayah %s — too tall for the frame, translation left off this card'
              % entry['ayah'])
    guard = 0
    while total > limit and scale > 0.40 and guard < 10:
        scale = max(0.40, min(scale * 0.93, limit / float(total)))
        (mushaf_blocks, tr_font, tr_lines, tr_line_h, rec_font, rec_h, total,
         mg, ga, gat) = build(scale, bool(tr_lines))
        guard += 1
    if guard:
        print('cards: ayah %s — mushaf line scaled to %.2f so it fits the frame'
              % (entry['ayah'], scale))

    if total > limit:
        raise ValueError("ayah %s cannot fit safely; split into smaller cards" % entry['ayah'])
    y = (h - total) / 2 + cfg['offset_y']
    cx = w / 2

    if args.panel == 'on':
        pad = args.panel_pad or int(cfg['tr_size'] * 1.6)
        widest = max([b[2] for b in mushaf_blocks] + [cfg['tr_max_w'] * 0.75])
        draw_panel(base, (cx - widest / 2 - pad, y - pad, cx + widest / 2 + pad,
                          y + total + pad), args.panel_alpha, args.panel_blur)

    for words, f, wd, ht, gap, kinds, bf in mushaf_blocks:
        draw_word_line(base, shadow, words, f, cx, y, MUSHAF_COLOR, gap, blur=16, offset=6,
                       colour=args.tajweed, kinds=kinds, body_font=bf,
                       outline=OUTLINES.get(args.outline), outline_width=args.outline_width)
        y += ht + mg
    if tr_lines:
        y += ga - mg

    for tl in tr_lines:
        draw_element(base, shadow, tl, tr_font, cx, y, TRANSLATION_COLOR, blur=9, offset=3,
                     stroke=2, stroke_col=(0, 0, 0, 170))
        y += tr_line_h

    if rec_font:
        y += gat
        draw_element(base, shadow, args.reciter_label, rec_font, cx, y, RECITER_COLOR, blur=8, offset=3,
                     stroke=2, stroke_col=(0, 0, 0, 190))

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
    tag = '-tajweed-p%d' % args.tajweed_palette if args.tajweed else ''
    pal = args.tajweed_palette if args.tajweed else None
    fonts = {p: page_font(args.font_dir, p, cache_dir, tag, pal) for p in pages}

    basmala = data.get('basmala')
    if basmala:
        render_basmala_card(basmala, args, args.size,
                            os.path.join(args.out, 'card-basmala.png'))

    split_list = [int(x) for x in args.split_ayahs.replace(' ', '').split(',') if x]
    # محمد's rule: never more than three mushaf lines of Arabic in one frame. An
    # ayah that runs longer is split even when nobody listed it, and the cut goes
    # at a line that ends on a waqf mark, nearest the balanced half (2+2, 3+2),
    # never 3+0.5.
    WAQF = '\u06d6\u06d7\u06d8\u06d9\u06da\u06db\u06dc'
    for entry in data['ayahs']:
        n = len(entry['fragments'])
        if n > MAX_LINES and entry['ayah'] not in split_list:
            split_list.append(entry['ayah'])
            print('cards: ayah %d needs %d lines -> splitting (max %d per frame)'
                  % (entry['ayah'], n, MAX_LINES))
    splits = {}
    for i, entry in enumerate(data['ayahs']):
        out = os.path.join(args.out, 'card-%03d.png' % i)
        if entry['ayah'] in split_list and len(entry['fragments']) > 1:
            frags = entry['fragments']
            n = len(frags)
            wc = []
            for f in frags:
                line = lines_by_id['%d:%d' % (f['page'], f['line'])]
                wc.append(sum(1 for w in line['words']
                              if w['ayah'] == entry['ayah'] and w.get('kind') == 'word'))
            tot = sum(wc) or n
            words = entry['translation'].split()
            # as many frames as the three-line cap needs (8 lines -> 3+3+2)
            nparts = max(2, -(-n // MAX_LINES))
            cuts = []
            at = 0
            acc = 0  # Arabic words covered by the frames already cut
            for part in range(nparts - 1):
                left_parts = nparts - part
                target = (n - at) / float(left_parts)
                best = None
                for kk in range(at + 1, n):
                    if kk - at > MAX_LINES:
                        break
                    if n - kk > MAX_LINES * (left_parts - 1):
                        continue
                    cost = abs((kk - at) - target)
                    line = lines_by_id['%d:%d' % (frags[kk - 1]['page'], frags[kk - 1]['line'])]
                    tail = [w for w in line['words'] if w['ayah'] == entry['ayah']]
                    if tail and any(ch in WAQF for ch in tail[-1]['text']):
                        cost -= 0.35
                    # prefer a cut where the translation also ends a clause, so a
                    # frame never stops on "and the" while staying aligned
                    acc_here = acc + sum(wc[at:kk])
                    en_i = int(round(acc_here / float(tot) * len(words)))
                    if 0 < en_i <= len(words):
                        tail_en = words[en_i - 1].rstrip()
                        if tail_en and tail_en[-1] in '.?!;:':
                            cost -= 0.3
                        elif tail_en and tail_en[-1] in ',،':
                            cost -= 0.2
                        else:
                            cost += 0.3
                    if best is None or cost < best[0]:
                        best = (cost, kk)
                if best is None:
                    best = (0, min(at + MAX_LINES, n - 1))
                cuts.append(best[1])
                acc += sum(wc[at:best[1]])
                at = best[1]
            bounds = [0] + cuts + [n]
            shares, acc = [], 0
            for b in range(len(bounds) - 1):
                acc += sum(wc[bounds[b]:bounds[b + 1]])
                shares.append(round(acc / float(tot), 4))
            names, startw, en_cuts = [], 0, []
            for j in range(len(bounds) - 1):
                # the English follows the Arabic share, but stops at a sentence
                # end near it rather than mid-phrase ("... and the")
                endw = len(words) if j == len(bounds) - 2 else aligned_cut_near(words, shares[j])
                endw = min(len(words), max(startw + 1, endw))
                # never end a frame on a bare connector: Pickthall runs long
                # sentences, so an exact cut can land on "and the". The words move
                # to the next frame, order untouched.
                while (j < len(bounds) - 2 and endw - startw > 4
                       and words[endw - 1].strip('.,;:!?').lower() in CONNECTORS):
                    endw -= 1
                part = dict(entry, fragments=frags[bounds[j]:bounds[j + 1]],
                            translation=' '.join(words[startw:endw]))
                name = 'card-%03d%s.png' % (i, 'abcdefgh'[j])
                render_card(part, lines_by_id, args, args.size, fonts,
                            os.path.join(args.out, name))
                names.append(name)
                en_cuts.append(endw)
                startw = endw
            # the frame boundary belongs to the Arabic: the English of a frame has
            # to reach the same point of the ayah. Checked here, not by eye.
            en_shares = [round(c / float(len(words)), 4) for c in en_cuts]
            diffs = [abs(a - b) for a, b in zip(shares, en_shares)]
            splits[str(entry['ayah'])] = {'cards': names, 'shares': shares,
                                          'en_shares': en_shares}
            print('cards: ayah %d split into %d frames (%s lines, shares %s)'
                  % (entry['ayah'], len(names),
                     '+'.join(str(bounds[k + 1] - bounds[k]) for k in range(len(bounds) - 1)),
                     ', '.join('%.2f' % v for v in shares)))
            print('cards: ayah %d alignment ar %s | en %s (max diff %.3f, limit %.2f)'
                  % (entry['ayah'],
                     ' '.join('%.2f' % v for v in shares),
                     ' '.join('%.2f' % v for v in en_shares), max(diffs), ALIGN_TOL))
            if max(diffs) > ALIGN_TOL:
                if n > MAX_LINES:
                    sys.exit('cards: ayah %d needs a reviewed translation cut; refusing to '
                             'shrink more than %d mushaf lines into one frame' % (entry['ayah'], MAX_LINES))
                # no cut keeps the translation on the Arabic's point: one card at
                # the smaller scale is better than a card showing the wrong part
                # of the translation, and a warning is better than a dead render
                print('cards: ayah %d cannot be split with the translation on the Arabic '
                      '(best %.3f, limit %.2f) — one card at the smaller scale'
                      % (entry['ayah'], max(diffs), ALIGN_TOL))
                for nm in names:
                    try:
                        os.unlink(os.path.join(args.out, nm))
                    except OSError:
                        pass
                splits.pop(str(entry['ayah']), None)
                render_card(entry, lines_by_id, args, args.size, fonts, out)
                continue
            continue
        render_card(entry, lines_by_id, args, args.size, fonts, out)

    if basmala and len(data['ayahs']):
        # ayah 1 may itself be split: the basmala sits on its first frame
        n0 = str(data['ayahs'][0]['ayah'])
        first = splits.get(n0, {}).get('cards', ['card-000.png'])[0]
        dy = align_basmala_to_ayah(os.path.join(args.out, 'card-basmala.png'),
                                   os.path.join(args.out, first))
        print('cards: basmala moved %+d px onto the ayah line' % dy)

    # background scrim: a light overall wash when the panel carries the contrast
    if args.panel == 'on':
        # the panel carries the contrast, so the frame stays bright — but the
        # top corner holds the logo, and a white sky there swallows it, so the
        # first 10% keeps a short dark falloff (130 -> 60) and fades out.
        stops = [(0.0, (3, 6, 16, 130)), (0.10, (3, 6, 16, 60)),
                 (0.30, (3, 6, 16, 30)), (0.55, (3, 6, 16, 50)),
                 (1.0, (3, 6, 16, 80))]
    else:
        stops = [(0.0, (3, 6, 16, 150)), (0.30, (3, 6, 16, 80)),
                 (0.55, (3, 6, 16, 122)), (1.0, (3, 6, 16, 190))]
    gradient(SIZES[args.size], stops).save(os.path.join(args.out, 'scrim.png'))
    if splits:
        json.dump(splits, open(os.path.join(args.out, 'splits.json'), 'w', encoding='utf-8'),
                  ensure_ascii=False, indent=1)
    print('cards: %d cards%s -> %s (%s)' % (len(data['ayahs']),
                                            ' + basmala' if basmala else '', args.out, args.size))


if __name__ == '__main__':
    main()
