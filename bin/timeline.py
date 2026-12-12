#!/usr/bin/env python3
"""Build a sample-accurate timeline from everyayah mp3 files.

Usage:
  python3 scripts/timeline.py --dir audio/078 --surah 78 --count 40 --lead 0.25 --out naba-timeline.json

Why not ffprobe durations: VBR mp3 headers lie (a 4.3 s error appeared on one file).
"""
import argparse, json, os, re, subprocess, tempfile

def decode_duration_and_speech(mp3, tmpdir):
    wav = os.path.join(tmpdir, os.path.basename(mp3) + '.wav')
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', mp3, '-ac', '1', '-ar', '16000', wav], check=True)
    dur = float(subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', wav],
                               capture_output=True, text=True).stdout)
    out = subprocess.run(['ffmpeg', '-hide_banner', '-i', wav, '-af', 'silencedetect=noise=-40dB:d=0.12', '-f', 'null', '-'],
                         capture_output=True, text=True).stderr
    ss = [float(x) for x in re.findall(r'silence_start: ([0-9.]+)', out)]
    se = [float(x) for x in re.findall(r'silence_end: ([0-9.]+)', out)]
    lead = se[0] if (ss and ss[0] < 0.05 and se) else 0.0
    end = ss[-1] if (ss and ss[-1] > dur - 0.4) else dur
    return dur, lead, end

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', required=True)
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--count', type=int, required=True)
    ap.add_argument('--lead', type=float, default=0.25)
    ap.add_argument('--out', default='timeline.json')
    a = ap.parse_args()
    files = [os.path.join(a.dir, '%03d%03d.mp3' % (a.surah, i)) for i in range(1, a.count + 1)]
    durs, leads, ends = [], [], []
    with tempfile.TemporaryDirectory() as tmp:
        for f in files:
            d, l, e = decode_duration_and_speech(f, tmp)
            durs.append(d); leads.append(l); ends.append(e)
    off, t = [], 0.0
    for d in durs:
        off.append(t); t += d
    starts = [off[i] + leads[i] for i in range(a.count)]
    ends_a = [off[i] + ends[i] for i in range(a.count)]
    b = [0.0]
    for i in range(1, a.count):
        cand = starts[i] - a.lead
        lo = ends_a[i - 1] + 0.02
        b.append(round(max(lo, cand), 3))
    b.append(round(t, 3))
    json.dump({'durs': durs, 'off': off, 'starts': starts, 'ends': ends_a, 'bounds': b, 'total': t},
              open(a.out, 'w'), indent=1)
    print('total %.3fs  frames@30 %d' % (t, round(t * 30)))

if __name__ == '__main__':
    main()
