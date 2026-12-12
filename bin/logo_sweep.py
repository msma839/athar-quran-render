#!/usr/bin/env python3
"""Build the أثر logo's specular sweep: a soft light band that travels across the
badge itself once every few seconds, masked by the badge's own alpha. The logo
file is never redrawn or rescaled — the sweep only brightens existing pixels.

  python3 bin/logo_sweep.py --logo assets/logo-badge.png --out work/logo-sweep \
      --period 7 --duration 0.55 --fps 30
"""
import argparse
import os

import numpy as np
from PIL import Image


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--logo', default='assets/logo-badge.png')
    ap.add_argument('--out', required=True)
    ap.add_argument('--period', type=float, default=7.0)
    ap.add_argument('--duration', type=float, default=0.55)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--strength', type=float, default=0.85)
    ap.add_argument('--band', type=float, default=0.55)
    args = ap.parse_args()

    logo = Image.open(args.logo).convert('RGBA')
    w, h = logo.size
    alpha = np.array(logo)[:, :, 3].astype(np.float32) / 255.0

    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # diagonal coordinate across the badge, normalised 0..1
    diag = (xx / max(w - 1, 1) * 0.75 + yy / max(h - 1, 1) * 0.25)
    diag = (diag - diag.min()) / (diag.max() - diag.min() + 1e-6)

    os.makedirs(args.out, exist_ok=True)
    frames = int(round(args.period * args.fps))
    sweep_frames = max(2, int(round(args.duration * args.fps)))

    for f in range(frames):
        img = np.zeros((h, w, 4), dtype=np.uint8)
        if f < sweep_frames:
            t = f / (sweep_frames - 1)
            centre = -args.band + t * (1 + 2 * args.band)
            # triangular band profile, soft edges
            band = np.clip(1.0 - np.abs(diag - centre) / args.band, 0.0, 1.0) ** 1.6
            # ease in/out so the sweep does not pop
            env = np.sin(np.pi * t) ** 0.8
            inten = band * env * args.strength * alpha
            img[:, :, :3] = 255
            img[:, :, 3] = np.clip(inten * 255, 0, 255).astype(np.uint8)
        Image.fromarray(img, 'RGBA').save(os.path.join(args.out, '%03d.png' % f))

    print('logo_sweep: %d frames (%0.2fs period) at %dx%d -> %s'
          % (frames, args.period, w, h, args.out))


if __name__ == '__main__':
    main()
