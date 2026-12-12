#!/usr/bin/env python3
"""Join rendered segments into the surah master and check the seams.

Segments are video-only and cut on card boundaries, so the join is a stream copy
(no re-encode, no second-generation quality loss) followed by one mux of the full
recitation. The audio is therefore decoded once, in one piece: there is no
per-segment audio that could drift or repeat at a seam.
"""
import argparse
import json
import os
import subprocess
import sys


def probe(path, key='duration'):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries',
                          'format=%s:stream=nb_frames,r_frame_rate,codec_name' % key,
                          '-of', 'json', path], capture_output=True, text=True)
    return json.loads(out.stdout or '{}')


def frames_of(path):
    info = probe(path)
    for st in info.get('streams', []):
        if st.get('nb_frames'):
            return int(st['nb_frames'])
    d = float(info.get('format', {}).get('duration', 0) or 0)
    return int(round(d * 30))


def duration_of(path):
    return float(probe(path).get('format', {}).get('duration', 0) or 0)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--parts', nargs='+', required=True)
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--work', default='work')
    ap.add_argument('--json', default='')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--card-counts', default='',
                    help='cards rendered per segment (comma list), so the seam check '
                         'knows which card starts at each seam')
    args = ap.parse_args()

    os.makedirs(args.work, exist_ok=True)
    lst = os.path.join(args.work, 'segments.txt')
    with open(lst, 'w') as f:
        for p in args.parts:
            f.write("file '%s'\n" % os.path.abspath(p))
    joined = os.path.join(args.work, 'joined-video.mp4')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst,
                    '-c', 'copy', joined], check=True)
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', joined, '-i', args.audio,
                    '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
                    '-ar', '48000', '-movflags', '+faststart', '-shortest', args.out], check=True)

    parts_frames = [frames_of(p) for p in args.parts]
    total = frames_of(args.out)
    seams, cum = [], 0
    for i, n in enumerate(parts_frames[:-1]):
        cum += n
        seams.append(round(cum / args.fps, 3))
    counts = [int(x) for x in args.card_counts.split(',') if x.strip()] if args.card_counts else []
    cards_at_seam, run = [], 0
    for c in counts[:-1]:
        run += c
        cards_at_seam.append(run)
    report = {
        'cards': cards_at_seam,
        'parts': len(args.parts),
        'part_frames': parts_frames,
        'sum_frames': sum(parts_frames),
        'joined_frames': total,
        'frame_mismatch': total - sum(parts_frames),
        'seams_at': seams,
        'duration': round(duration_of(args.out), 3),
        'passed': abs(total - sum(parts_frames)) <= 1,
    }
    if args.json:
        json.dump(report, open(args.json, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    print('join-segments: %d parts %s -> %d frames (sum %d, mismatch %+d), seams %s'
          % (report['parts'], parts_frames, total, sum(parts_frames), report['frame_mismatch'],
             [round(s, 2) for s in seams]))
    print('join-segments: %s' % ('passed' if report['passed'] else 'FAILED'))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
