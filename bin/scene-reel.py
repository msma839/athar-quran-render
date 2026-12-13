#!/usr/bin/env python3
"""One continuous background reel for a surah: calm nature scenes that change
every ~50 s with a short crossfade, so a long surah never sits on one shot.

  python3 bin/scene-reel.py --surah 67 --seconds 500 --out work/bg-67.mp4 --work work/bg-67

Clips and their licences live in assets/backgrounds.json. A short surah (under
--single-below seconds) gets one clip and no reel at all — nothing to change.

Prints the path of the background to use, so a workflow can do:

  BG=$(python3 bin/scene-reel.py --surah 67 --seconds 500 --out ... --work ...)
"""
import argparse
import json
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def run(cmd, what):
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0:
        sys.exit('scene-reel: %s failed\n%s' % (what, p.stderr.strip()[-1200:]))


def probe(path, entries):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', entries, '-of', 'csv=p=0', path],
                         capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit('scene-reel: cannot probe %s' % path)
    return out.stdout.strip()


def fetch(clip, work):
    dest = os.path.join(work, '%s.mp4' % clip['id'])
    if os.path.exists(dest) and os.path.getsize(dest) > 100000:
        return dest
    os.makedirs(work, exist_ok=True)
    run(['curl', '-fsSL', '--retry', '5', '--retry-delay', '3', '--retry-all-errors',
         '-A', 'athar-render/1.0 (https://github.com/msma839/athar-quran-render)',
         '-o', dest, clip['url']], 'downloading %s' % clip['id'])
    return dest


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--seconds', type=float, required=True, help='length of the recitation')
    ap.add_argument('--out', required=True)
    ap.add_argument('--work', required=True)
    ap.add_argument('--scene', type=float, default=50.0, help='seconds per scene')
    ap.add_argument('--xfade', type=float, default=0.8)
    ap.add_argument('--single-below', type=float, default=95.0,
                    help='under this length the surah keeps one scene')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--size', default='16x9')
    ap.add_argument('--pool', default='', help='override: comma separated clip ids')
    a = ap.parse_args()

    w, h = (1920, 1080) if a.size == '16x9' else (1080, 1920)
    book = json.load(open(os.path.join(HERE, 'assets', 'backgrounds.json'), encoding='utf-8'))
    clips = {c['id']: c for c in book['clips']}
    sig = book['surahs'].get(str(a.surah))
    if not sig:
        sys.exit('scene-reel: no background assigned to surah %d' % a.surah)

    if a.pool:
        order = [p.strip() for p in a.pool.split(',') if p.strip()]
    else:
        pool = book['pools'][sig['pool']]
        # start at this surah's own scene, then walk the same-mood pool
        i = pool.index(sig['id'])
        order = pool[i:] + pool[:i]

    if a.seconds < a.single_below or len(order) == 1:
        clip = clips[order[0]]
        path = fetch(clip, a.work)
        print(path)
        return

    # every crossfade eats its own overlap, and a source clip can come up a
    # frame or two short of the requested slice, so ask for a margin and let
    # the final -t trim it back to the recitation's length.
    need = a.seconds + a.xfade + 2 * a.scene
    scenes = []
    while len(scenes) * a.scene < need:
        scenes.append(order[len(scenes) % len(order)])
    paths = [fetch(clips[cid], a.work) for cid in scenes]

    cmd = ['ffmpeg', '-v', 'error', '-y']
    for p in paths:
        cmd += ['-stream_loop', '-1', '-t', '%.3f' % (a.scene + a.xfade), '-i', p]
    fc = []
    for i in range(len(paths)):
        fc.append('[%d:v]scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,'
                  'fps=%d,format=yuv420p,setpts=PTS-STARTPTS[v%d]' % (i, w, h, w, h, a.fps, i))
    last = 'v0'
    for i in range(1, len(paths)):
        out = 'x%d' % i
        fc.append('[%s][v%d]xfade=transition=fade:duration=%.3f:offset=%.3f[%s]'
                  % (last, i, a.xfade, (i - 1) * a.scene, out))
        last = out
    cmd += ['-filter_complex', ';'.join(fc), '-map', '[%s]' % last,
            '-t', '%.3f' % a.seconds, '-r', str(a.fps),
            '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '18', '-pix_fmt', 'yuv420p',
            '-an', a.out]
    run(cmd, 'building the scene reel')

    dur = float(probe(a.out, 'format=duration') or 0)
    if dur < a.seconds - 1.0:
        # last resort: loop what we have up to the recitation's length instead
        # of handing compose a background that runs out mid-surah
        print('scene-reel: reel came out %.2fs for %.2fs — looping it to length'
              % (dur, a.seconds), file=sys.stderr)
        run(['ffmpeg', '-v', 'error', '-y', '-stream_loop', '-1', '-i', a.out,
             '-t', '%.3f' % a.seconds, '-c', 'copy', a.out + '.loop.mp4'], 'looping the reel')
        os.replace(a.out + '.loop.mp4', a.out)
        dur = float(probe(a.out, 'format=duration') or 0)
        if dur < a.seconds - 1.0:
            sys.exit('scene-reel: reel is still %.2fs for a %.2fs recitation' % (dur, a.seconds))
    print(a.out)


if __name__ == '__main__':
    main()
