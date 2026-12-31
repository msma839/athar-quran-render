#!/usr/bin/env python3
"""3-second ident card between surahs — same background, scrim, badge and grade
as the surah videos, so a concat -c copy stream never breaks identity.

    python3 bin/ident.py --name "سورة النبأ" --bg bg.mp4 --out idents/078.mp4 \
        --still idents/078.png --work work/ident-078
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cards  # reuse the accepted card look: gradient scrim, shadowed text, colours
import compose  # the ident carries the same adaptive dim as the surah frames
from PIL import Image, ImageDraw, ImageFont

LOGO = {'16x9': (132, 48, 40), '9x16': (132, 60, 60)}
FADE = 0.12
TITLE_SIZE = {'16x9': 188, '9x16': 96}
JUZ_SIZE = {'16x9': 52, '9x16': 40}
NUM_SIZE = {'16x9': 62, '9x16': 46}
RECITER_SIZE = {'16x9': 46, '9x16': 34}
BRAND_SIZE = {'16x9': 56, '9x16': 40}
BRAND_EN_SIZE = {'16x9': 30, '9x16': 24}
GAPS = {'16x9': (26, 36, 40, 12), '9x16': (18, 24, 28, 8)}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('ident: %s\n%s' % (cmd[0], r.stderr.strip()[-600:]))


def arabic_digits(n):
    return str(n).translate(str.maketrans('0123456789', '٠١٢٣٤٥٦٧٨٩'))


def tracked_width(draw, text, font, tracking):
    return sum(draw.textlength(ch, font=font) for ch in text) + tracking * (len(text) - 1)


def draw_tracked(base, shadow, text, font, cx, top, fill, tracking, blur=8, offset=3):
    probe = ImageDraw.Draw(base)
    w = tracked_width(probe, text, font, tracking)
    x = cx - w / 2.0
    for layer, col, dx, dy in ((shadow, (0, 0, 0, 255), offset, offset), (base, fill, 0, 0)):
        d = ImageDraw.Draw(layer)
        xx = x
        for ch in text:
            d.text((xx + dx, top + dy), ch, font=font, fill=col)
            xx += probe.textlength(ch, font=font) + tracking


def build_card(name, number, juz, brand, brand_en, size_key, assets, out_png, num_prefix='السورة',
               reciter=''):
    size = cards.SIZES[size_key]
    w, h = size
    base = Image.new('RGBA', size, (0, 0, 0, 0))
    shadow = Image.new('RGBA', size, (0, 0, 0, 0))
    f_juz = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'), JUZ_SIZE[size_key])
    f_title = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'), TITLE_SIZE[size_key])
    f_num = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'), NUM_SIZE[size_key])
    f_rec = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'), RECITER_SIZE[size_key])
    f_brand = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'), BRAND_SIZE[size_key])
    f_en = ImageFont.truetype(os.path.join(assets, 'fonts', 'DejaVuSerif.ttf'), BRAND_EN_SIZE[size_key])
    probe = ImageDraw.Draw(Image.new('RGBA', (10, 10)))
    _, juz_h, _ = cards.line_box(probe, juz, f_juz)
    _, title_h, _ = cards.line_box(probe, name, f_title)
    _, num_h, _ = cards.line_box(probe, ((num_prefix + ' ') if num_prefix else '') + arabic_digits(number), f_num)
    rec_h = 0
    if reciter:
        _, rec_h, _ = cards.line_box(probe, reciter, f_rec)
    _, brand_h, _ = cards.line_box(probe, brand, f_brand)
    en_h = BRAND_EN_SIZE[size_key]
    g1, g2, g3, g4 = GAPS[size_key]
    total = juz_h + g1 + title_h + g2 + num_h + (g4 + rec_h if reciter else 0) + g3 + brand_h + g4 + en_h
    y = int((h - total) / 2) - int(0.01 * h)
    cards.draw_element(base, shadow, juz, f_juz, w // 2, y, cards.RECITER_COLOR, blur=8, offset=3)
    y += juz_h + g1
    cards.draw_element(base, shadow, name, f_title, w // 2, y, cards.MUSHAF_COLOR, blur=16, offset=6)
    y += title_h + g2
    num_txt = ((num_prefix + ' ') if num_prefix else '') + arabic_digits(number)
    num_w = probe.textlength(num_txt, font=f_num)
    cards.draw_element(base, shadow, num_txt, f_num, w // 2, y, cards.RECITER_COLOR, blur=8, offset=3)
    d = ImageDraw.Draw(base)
    rule_w = int(0.055 * w)
    gap = int(0.022 * w)
    ry = y + num_h / 2
    for x0 in (w // 2 - num_w / 2 - gap - rule_w, w // 2 + num_w / 2 + gap):
        d.line([(x0, ry), (x0 + rule_w, ry)], fill=(227, 182, 77, 190), width=2)
    y += num_h + g3
    if reciter:
        cards.draw_element(base, shadow, reciter, f_rec, w // 2, y, cards.RECITER_COLOR, blur=6, offset=2)
        y += rec_h + g4
    cards.draw_element(base, shadow, brand, f_brand, w // 2, y, cards.RECITER_COLOR, blur=8, offset=3)
    y += brand_h + g4
    draw_tracked(base, shadow, brand_en, f_en, w // 2, y, (255, 255, 255, 205), tracking=BRAND_EN_SIZE[size_key] * 0.55)
    base.save(out_png)
    return out_png


def build_scrim(size_key, out_png):
    # the same full-frame wash the surah cards sit on
    stops = [(0.0, (3, 6, 16, 150)), (0.30, (3, 6, 16, 80)),
             (0.55, (3, 6, 16, 122)), (1.0, (3, 6, 16, 190))]
    cards.gradient(cards.SIZES[size_key], stops).save(out_png)
    return out_png


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--name', required=True, help='e.g. "سورة النبأ"')
    ap.add_argument('--number', type=int, default=0, help='surah number shown under the title')
    ap.add_argument('--num-prefix', default='السورة', help='word before the number (empty hides it)')
    ap.add_argument('--juz', default='جزء عم', help='juz line above the title (empty hides it)')
    ap.add_argument('--reciter', default='', help='reciter line under the number (empty hides it)')
    ap.add_argument('--brand', default='أثر')
    ap.add_argument('--brand-en', default='ATHAR')
    ap.add_argument('--bg', required=True)
    ap.add_argument('--bg-offset', type=float, default=2.0, help='seconds into the background clip')
    ap.add_argument('--zoom', type=float, default=0.08, help='slow push-in over the 3s (0 turns it off)')
    ap.add_argument('--seconds', type=float, default=3.0)
    ap.add_argument('--size', default='16x9', choices=sorted(cards.SIZES))
    ap.add_argument('--assets', default='assets')
    ap.add_argument('--logo', default='assets/logo-badge.png')
    ap.add_argument('--lut', default='assets/luts/athar-soft.cube')
    ap.add_argument('--crf', type=int, default=23)
    ap.add_argument('--preset', default='veryfast')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--work', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--still', default='')
    a = ap.parse_args()

    w, h = cards.SIZES[a.size]
    os.makedirs(a.work, exist_ok=True)
    for p in (a.out, a.still):
        if p:
            os.makedirs(os.path.dirname(os.path.abspath(p)) or '.', exist_ok=True)

    card = build_card(a.name, a.number, a.juz, a.brand, a.brand_en, a.size, a.assets,
                      os.path.join(a.work, 'card-ident.png'), a.num_prefix, a.reciter)
    scrim = build_scrim(a.size, os.path.join(a.work, 'scrim.png'))

    # background plate: the same motion + grade the surah videos use
    vf = ('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d'
          % (w, h, w, h, a.fps))
    if a.zoom:
        # a slow push-in on top of the clip: the ident always reads as moving,
        # even on a calm scene, and it hides the cut into the surah that follows
        frames = max(1, int(round(a.seconds * a.fps)))
        vf += (",zoompan=z='min(1.0+%.6f*on,%.3f)':x='iw/2-(iw/zoom/2)':"
               "y='ih/2-(ih/zoom/2)':d=1:s=%dx%d:fps=%d"
               % (a.zoom / frames, 1.0 + a.zoom, w, h, a.fps))
    vf += ',eq=contrast=1.03:saturation=1.02'
    if a.lut:
        vf += ',lut3d=file=%s' % a.lut
    vf += ',format=yuv420p'
    plate = os.path.join(a.work, 'plate.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % a.bg_offset, '-t', '%.3f' % a.seconds,
         '-i', a.bg, '-vf', vf, '-r', str(a.fps), '-c:v', 'libx264', '-preset', a.preset,
         '-crf', '14', '-pix_fmt', 'yuv420p', plate])

    lh, lmr, lmt = LOGO[a.size]
    fade = min(FADE, a.seconds / 3.0)
    # same adaptive dim as the surah frames, so a cut from an ident into a
    # surah never changes the tone of the background
    fc = ['[0:v]setsar=1,format=gbrp,split[bgA][bgB]',
          "[bgB]format=gray,lutyuv=y='clip(255-(val-%d)*%.2f,0,255)'[bgkeep]"
          % (compose.DIM_KNEE, compose.DIM_SLOPE),
          '[bgA][bgkeep]blend=all_mode=multiply[dimmed]',
          '[dimmed][1:v]overlay=0:0[bg]',
          '[2:v]format=rgba,fade=t=in:st=0:d=%.2f:alpha=1,fade=t=out:st=%.2f:d=%.2f:alpha=1[card]'
          % (fade, max(0.0, a.seconds - fade), fade),
          '[bg][card]overlay=0:0[c1]',
          "[3:v]scale=-1:%d,format=rgba,eq=brightness='0.045*sin(2*PI*t/5)'[logo]" % lh,
          '[c1][logo]overlay=%d:%d,format=yuv420p[vout]' % (w - lmr - int(lh * 95 / 132), lmt)]
    cmd = ['ffmpeg', '-v', 'error', '-y',
           '-i', plate,
           '-loop', '1', '-framerate', str(a.fps), '-i', scrim,
           '-loop', '1', '-framerate', str(a.fps), '-i', card,
           '-loop', '1', '-framerate', str(a.fps), '-i', a.logo,
           '-f', 'lavfi', '-t', '%.3f' % a.seconds, '-i',
           'anullsrc=channel_layout=stereo:sample_rate=48000',
           '-filter_complex', ';'.join(fc), '-map', '[vout]', '-map', '4:a',
           '-t', '%.3f' % a.seconds, '-r', str(a.fps),
           '-c:v', 'libx264', '-preset', a.preset, '-crf', str(a.crf),
           '-profile:v', 'high', '-level', '4.1', '-pix_fmt', 'yuv420p',
           '-c:a', 'aac', '-b:a', '192k', '-ar', '48000', '-ac', '2',
           '-movflags', '+faststart', a.out]
    run(cmd)
    if a.still:
        run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % (a.seconds / 2), '-i', a.out,
             '-frames:v', '1', a.still])
    print('ident: %s (%.1fs, %dx%d, %dfps) %s' % (a.out, a.seconds, w, h, a.fps,
                                                  ('+ %s' % a.still) if a.still else ''))


if __name__ == '__main__':
    main()
