#!/usr/bin/env python3
"""Write the أثر colour grade as a .cube LUT.

One subtle grade for every video: a gentle gamma lift that darkens the midtones
and shadows a little (so the light mushaf ink and the coloured tajweed marks sit
above the background) with a touch of desaturation. Nothing clipped, nothing
shifted in hue, so it reads as the same scene, slightly calmer.
"""
import argparse
import os

GAMMA = 1.12        # >1 darkens midtones, leaves white untouched
SAT = 0.96          # 4% toward luma
SIZE = 33


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default='assets/luts/athar-soft.cube')
    ap.add_argument('--gamma', type=float, default=GAMMA)
    ap.add_argument('--sat', type=float, default=SAT)
    args = ap.parse_args()
    os.makedirs(os.path.dirname(args.out), exist_ok=True)

    def grade(v):
        v = max(0.0, min(1.0, v)) ** args.gamma
        return v

    with open(args.out, 'w', encoding='utf-8') as f:
        f.write('TITLE "athar-soft"\n')
        f.write('# subtle darkening grade for the أثر channel\n')
        f.write('LUT_3D_SIZE %d\n' % SIZE)
        f.write('DOMAIN_MIN 0.0 0.0 0.0\nDOMAIN_MAX 1.0 1.0 1.0\n')
        for b in range(SIZE):
            for g in range(SIZE):
                for r in range(SIZE):
                    R, G, B = grade(r / (SIZE - 1)), grade(g / (SIZE - 1)), grade(b / (SIZE - 1))
                    y = 0.2126 * R + 0.7152 * G + 0.0722 * B
                    R = y + (R - y) * args.sat
                    G = y + (G - y) * args.sat
                    B = y + (B - y) * args.sat
                    f.write('%.6f %.6f %.6f\n' % (max(0.0, min(1.0, R)),
                                                  max(0.0, min(1.0, G)),
                                                  max(0.0, min(1.0, B))))
    print('make-lut: %s (%d^3, gamma %.2f, sat %.2f)' % (args.out, SIZE, args.gamma, args.sat))


if __name__ == '__main__':
    main()
