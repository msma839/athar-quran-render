#!/usr/bin/env python3
"""Build the corner badge used inside the surah videos: the real أثر logo with
the channel name «أثر» beside it, on one transparent strip.

  python3 bin/make-brand-strip.py --out assets/logo-badge-name.png

The logo itself is never redrawn, recoloured or scaled up: it is pasted at its
native pixel size at the right end of the strip, so the strip's right edge sits
exactly where the bare badge used to, and the name grows leftward into empty
background. compose.py overlays the strip at that corner.
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logo', default='assets/logo-badge.png')
    ap.add_argument('--out', default='assets/logo-badge-name.png')
    ap.add_argument('--text', default='أثر')
    ap.add_argument('--font', default='assets/fonts/Amiri-Regular.ttf')
    ap.add_argument('--size', type=int, default=66, help='name height in px (strip height = logo height)')
    ap.add_argument('--gap', type=int, default=22)
    ap.add_argument('--alpha', type=float, default=0.72)
    ap.add_argument('--colour', default='efe3c8')
    a = ap.parse_args()

    logo = Image.open(a.logo).convert('RGBA')
    lw, lh = logo.size
    font = ImageFont.truetype(a.font, a.size)

    probe = ImageDraw.Draw(Image.new('RGBA', (8, 8)))
    box = probe.textbbox((0, 0), a.text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]

    W = tw + a.gap + lw
    strip = Image.new('RGBA', (W, lh), (0, 0, 0, 0))
    layer = Image.new('RGBA', (W, lh), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    rgb = tuple(int(a.colour[i:i + 2], 16) for i in (0, 2, 4))
    x = 0 - box[0]
    y = (lh - th) / 2.0 - box[1]
    d.text((x + 2, y + 2), a.text, font=font, fill=(0, 0, 0, int(140 * a.alpha)))
    d.text((x, y), a.text, font=font, fill=rgb + (int(255 * a.alpha),))
    strip.alpha_composite(layer)
    strip.alpha_composite(logo, (W - lw, 0))

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    strip.save(a.out)
    print('brand strip: %s (%dx%d, logo %dx%d at the right edge)'
          % (a.out, W, lh, lw, lh))


if __name__ == '__main__':
    main()
