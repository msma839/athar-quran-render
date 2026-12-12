#!/usr/bin/env python3
"""Upload one finished surah to the Internet Archive from CI.

  python3 bin/upload_archive.py --surah 108 --video out/surah-108-16x9.mp4 \
      --verify out/verify-108.json --timeline work/surah-108/timeline.json

Keys come from the environment (IA_ACCESS_KEY / IA_SECRET_KEY, set as repository
secrets). Nothing here prints them, and nothing is written to disk but the files
being uploaded. A failed upload exits 1 so the caller can keep the job green and
say the upload needs a retry.
"""
import argparse
import json
import os
import sys

ITEM = 'athar-juz-amma-%03d'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--video', required=True)
    ap.add_argument('--verify', default='')
    ap.add_argument('--timeline', default='')
    ap.add_argument('--size', default='16x9')
    ap.add_argument('--meta-dir', default='archive/meta')
    args = ap.parse_args()

    ak = os.environ.get('IA_ACCESS_KEY', '').strip()
    sk = os.environ.get('IA_SECRET_KEY', '').strip()
    if not ak or not sk:
        print('upload: IA_ACCESS_KEY / IA_SECRET_KEY are not set', file=sys.stderr)
        return 2

    ident = ITEM % args.surah
    meta_path = os.path.join(args.meta_dir, '%03d.json' % args.surah)
    if not os.path.exists(meta_path):
        print('upload: metadata missing: %s' % meta_path, file=sys.stderr)
        return 2
    meta = json.load(open(meta_path, encoding='utf-8'))

    import internetarchive as ia

    # stage the files under the names the item should carry
    import shutil
    import tempfile
    stage = tempfile.mkdtemp(prefix='ia-')
    plan = [(args.video, '%03d-%s.mp4' % (args.surah, args.size))]
    if args.verify and os.path.exists(args.verify):
        plan.append((args.verify, 'verify-%03d.json' % args.surah))
    if args.timeline and os.path.exists(args.timeline):
        plan.append((args.timeline, 'timeline-%03d.json' % args.surah))
    paths = []
    try:
        for src, name in plan:
            dst = os.path.join(stage, name)
            shutil.copy2(src, dst)
            paths.append(dst)
        # the Archive throttles new accounts hard: back off instead of hammering
        import time
        for attempt in range(3):
            try:
                ia.upload(ident, paths, metadata=meta, access_key=ak, secret_key=sk,
                          retries=3, retries_sleep=20, verbose=False)
                break
            except Exception as e:
                msg = str(e)
                throttled = 'request rate' in msg or 'spam' in msg
                if not throttled or attempt == 2:
                    raise
                wait = 300 * (attempt + 1)
                print('archive.org throttled — waiting %ds before retry' % wait, flush=True)
                time.sleep(wait)
    except Exception as e:
        print('upload failed for %s: %s' % (ident, type(e).__name__), file=sys.stderr)
        print(str(e)[:400], file=sys.stderr)
        return 1
    finally:
        shutil.rmtree(stage, ignore_errors=True)

    print('https://archive.org/details/%s' % ident)
    return 0


if __name__ == '__main__':
    sys.exit(main())
