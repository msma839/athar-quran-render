#!/usr/bin/env python3
"""Build surahs/NNN.json + surahs/NNN.srt for every surah whose render artifact
is on disk.

  python3 bin/make_surah_files.py --art /downloads/ia/art --audio-dir /downloads/ia/audio

Skips surahs whose files already exist (pass --force to rebuild). Downloads the
recitation once per surah, because the boundary type of every cut is decided by
listening for a real pause in that audio.
"""
import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request

UA = 'athar-render/1.0 (https://github.com/msma839/athar-quran-render)'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def find(art_root, num):
    data = timeline = None
    for base, _d, files in os.walk(art_root):
        if ('surah-%d' % num) not in base:
            continue
        if 'data.json' in files:
            data = os.path.join(base, 'data.json')
        if 'timeline.json' in files:
            timeline = os.path.join(base, 'timeline.json')
    return data, timeline


def audio_for(num, url, audio_dir):
    os.makedirs(audio_dir, exist_ok=True)
    path = os.path.join(audio_dir, '%03d.mp3' % num)
    if os.path.exists(path) and os.path.getsize(path) > 10000:
        return path
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': UA})
            with urllib.request.urlopen(req, timeout=300) as r, open(path, 'wb') as f:
                f.write(r.read())
            return path
        except Exception as e:
            print('  audio retry %d for %d: %s' % (attempt + 1, num, e))
            time.sleep(5 * (attempt + 1))
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--art', default='/downloads/ia/art')
    ap.add_argument('--audio-dir', default='/downloads/ia/audio')
    ap.add_argument('--only', default='')
    ap.add_argument('--force', action='store_true')
    args = ap.parse_args()

    only = {int(x) for x in args.only.replace(',', ' ').split()} if args.only else None
    surahs_json = json.load(open(os.path.join(ROOT, 'surahs.json'), encoding='utf-8'))
    out_dir = os.path.join(ROOT, 'surahs')
    os.makedirs(out_dir, exist_ok=True)
    built, skipped, missing = [], [], []

    for num in range(78, 115):
        if only and num not in only:
            continue
        out_json = os.path.join(out_dir, '%03d.json' % num)
        if os.path.exists(out_json) and not args.force:
            skipped.append(num)
            continue
        data, timeline = find(args.art, num)
        if not data or not timeline:
            missing.append(num)
            continue
        url = (surahs_json.get(str(num)) or {}).get('audio', '')
        audio = audio_for(num, url, args.audio_dir)
        if not audio:
            print('  no audio for %d' % num)
            missing.append(num)
            continue
        r = subprocess.run([sys.executable, os.path.join(ROOT, 'bin', 'surahfile.py'),
                            '--surah', str(num), '--data', data, '--timeline', timeline,
                            '--audio', audio, '--out', out_json],
                           capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr.strip())
        if r.returncode == 0:
            built.append(num)
        else:
            missing.append(num)

    print('built: %s' % built)
    if skipped:
        print('already there: %s' % skipped)
    if missing:
        print('waiting for: %s' % missing)
    return 0 if not missing else 1


if __name__ == '__main__':
    sys.exit(main())
