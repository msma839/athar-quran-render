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
from PIL import Image, ImageDraw, ImageFont

LOGO = {'16x9': (132, 48, 40), '9x16': (132, 60, 60)}
FADE = 0.12
TITLE_SIZE = {'16x9': 205, '9x16': 104}
BRAND_SIZE = {'16x9': 70, '9x16': 44}
TITLE_TOP = {'16x9': 372, '9x16': 690}
BRAND_GAP = {'16x9': 34, '9x16': 24}


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('ident: %s\n%s' % (cmd[0], r.stderr.strip()[-600:]))


def build_card(name, brand, size_key, assets, out_png):
    size = cards.SIZES[size_key]
    w, h = size
    base = Image.new('RGBA', size, (0, 0, 0, 0))
    shadow = Image.new('RGBA', size, (0, 0, 0, 0))
    title_font = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'),
                                    TITLE_SIZE[size_key])
    brand_font = ImageFont.truetype(os.path.join(assets, 'fonts', 'Amiri-Regular.ttf'),
                                    BRAND_SIZE[size_key])
    probe = ImageDraw.Draw(Image.new('RGBA', (10, 10)))
    _, title_h, _ = cards.line_box(probe, name, title_font)
    top = TITLE_TOP[size_key]
    cards.draw_element(base, shadow, name, title_font, w // 2, top,
                       cards.MUSHAF_COLOR, blur=16, offset=6)
    cards.draw_element(base, shadow, brand, brand_font, w // 2, top + title_h + BRAND_GAP[size_key],
                       cards.RECITER_COLOR, blur=8, offset=3)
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
    ap.add_argument('--brand', default='أثر')
    ap.add_argument('--bg', required=True)
    ap.add_argument('--bg-offset', type=float, default=2.0, help='seconds into the background clip')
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

    card = build_card(a.name, a.brand, a.size, a.assets, os.path.join(a.work, 'card-ident.png'))
    scrim = build_scrim(a.size, os.path.join(a.work, 'scrim.png'))

    # background plate: the same motion + grade the surah videos use
    vf = ('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d,'
          'eq=contrast=1.03:saturation=1.02') % (w, h, w, h, a.fps)
    if a.lut:
        vf += ',lut3d=file=%s' % a.lut
    vf += ',format=yuv420p'
    plate = os.path.join(a.work, 'plate.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % a.bg_offset, '-t', '%.3f' % a.seconds,
         '-i', a.bg, '-vf', vf, '-r', str(a.fps), '-c:v', 'libx264', '-preset', a.preset,
         '-crf', '14', '-pix_fmt', 'yuv420p', plate])

    lh, lmr, lmt = LOGO[a.size]
    fade = min(FADE, a.seconds / 3.0)
    fc = ['[0:v]setsar=1[base]', '[base][1:v]overlay=0:0[bg]',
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
