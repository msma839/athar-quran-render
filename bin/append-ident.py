#!/usr/bin/env python3
"""Close a surah file with the 3-second ident of the surah that follows it.

  python3 bin/append-ident.py --video out/surah-067-16x9.mp4 \
      --ident out/ident-068.mp4 --out out/surah-067-16x9-full.mp4

The two files are joined with a stream copy (no re-encode): the playlist then
holds one object per surah — the surah plus the card of the next one — and the
audio of the surah never moves. A copy concat only stays in sync when both
sides share codec, geometry, frame rate and audio layout, so this refuses to
write anything when they differ instead of shipping a file that drifts.
"""
import argparse
import json
import os
import subprocess
import sys


def probe(path):
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries',
         'stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels'
         ':format=duration', '-of', 'json', path],
        capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit('append-ident: cannot probe %s: %s' % (path, out.stderr.strip()[-400:]))
    return json.loads(out.stdout)


def layout(info, path):
    v = a = None
    for s in info.get('streams', []):
        if s.get('codec_type') == 'video' and v is None:
            v = (s.get('codec_name'), s.get('width'), s.get('height'), s.get('pix_fmt'),
                 s.get('r_frame_rate'))
        if s.get('codec_type') == 'audio' and a is None:
            a = (s.get('codec_name'), s.get('sample_rate'), s.get('channels'))
    if v is None or a is None:
        sys.exit('append-ident: %s has no video+audio pair (v=%s a=%s)' % (path, v, a))
    return v, a


def duration(info):
    return float(info.get('format', {}).get('duration') or 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--ident', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--tolerance', type=float, default=0.35,
                    help='allowed difference between the joined and the summed duration')
    a = ap.parse_args()

    vi, ii = probe(a.video), probe(a.ident)
    vl, al = layout(vi, a.video)
    vli, ali = layout(ii, a.ident)
    if vl != vli:
        sys.exit('append-ident: video layout differs\n  surah: %s\n  ident: %s' % (vl, vli))
    if al != ali:
        sys.exit('append-ident: audio layout differs\n  surah: %s\n  ident: %s' % (al, ali))

    dv, di = duration(vi), duration(ii)
    if di < 1.0 or di > 8.0:
        sys.exit('append-ident: the ident is %.2fs — expected a short card' % di)

    os.makedirs(os.path.dirname(os.path.abspath(a.out)) or '.', exist_ok=True)
    lst = a.out + '.txt'
    with open(lst, 'w', encoding='utf-8') as f:
        for p in (a.video, a.ident):
            f.write("file '%s'\n" % os.path.abspath(p).replace("'", "'\\''"))

    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0',
                        '-i', lst, '-c', 'copy', '-movflags', '+faststart', a.out],
                       capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit('append-ident: concat failed: %s' % r.stderr.strip()[-800:])
    os.remove(lst)

    jo = probe(a.out)
    dj = duration(jo)
    want = dv + di
    if abs(dj - want) > a.tolerance:
        sys.exit('append-ident: joined %.2fs, expected %.2fs (surah %.2fs + ident %.2fs)'
                 % (dj, want, dv, di))
    jv, ja = layout(jo, a.out)
    if jv != vl or ja != al:
        sys.exit('append-ident: the joined file changed layout (%s / %s)' % (jv, ja))
    print('append-ident: %s  %.2fs = surah %.2fs + ident %.2fs (%s / %s)'
          % (a.out, dj, dv, di, jv[0], ja[0]))


if __name__ == '__main__':
    main()
