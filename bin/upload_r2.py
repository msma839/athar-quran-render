#!/usr/bin/env python3
"""Upload one finished surah to Cloudflare R2 (S3 API).

  python3 bin/upload_r2.py --surah 108 --video out/surah-108-16x9.mp4 \
      --verify out/verify-108.json --timeline work/surah-108/timeline.json

Environment: R2_ACCOUNT_ID, R2_BUCKET, R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY.
Keys are never printed. The bucket stays private for writes: only the account's
credentials can PUT; public access is read-only through the bucket's public URL.
Prints the object URL (when R2_PUBLIC_BASE is set) and exits 1 on failure.
"""
import argparse
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--video', required=True)
    ap.add_argument('--verify', default='')
    ap.add_argument('--timeline', default='')
    ap.add_argument('--vtt', default='')
    ap.add_argument('--size', default='16x9')
    ap.add_argument('--prefix', default='')
    ap.add_argument('--slug', default='',
                    help='surah slug appended to the object name, e.g. al-mulk -> '
                         'athar-067-al-mulk.mp4 (empty keeps athar-juz-amma-067.mp4)')
    ap.add_argument('--name-template', default='',
                    help='override the video object name; %03d is the surah number')
    args = ap.parse_args()

    need = ['R2_ACCOUNT_ID', 'R2_BUCKET', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY']
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        print('r2: missing env: %s' % ', '.join(missing), file=sys.stderr)
        return 2

    # a bad cut must not reach a public bucket: refuse to publish a timeline with
    # an ayah window under a second, or a surah whose basmala window is missing.
    if args.timeline and os.path.exists(args.timeline):
        import json as _json
        tl = _json.load(open(args.timeline, encoding='utf-8'))
        b = tl['bounds']
        windows = [round(b[i + 1] - b[i], 2) for i in range(len(b) - 1)]
        if windows and min(windows) < 1.0:
            print('r2: refusing to upload surah %d — ayah %d window is only %.2fs'
                  % (args.surah, windows.index(min(windows)) + 1, min(windows)), file=sys.stderr)
            return 3
        if args.surah not in (1, 9) and not tl.get('basmala'):
            print('r2: refusing to upload surah %d — no basmala window in the timeline'
                  % args.surah, file=sys.stderr)
            return 3

    import boto3
    from botocore.config import Config

    endpoint = 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID']
    s3 = boto3.client('s3', endpoint_url=endpoint,
                      aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
                      aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
                      region_name='auto', config=Config(signature_version='s3v4'))
    bucket = os.environ['R2_BUCKET']
    prefix = (args.prefix or '').strip('/')
    if prefix:
        prefix += '/'

    if args.name_template:
        vid_name = args.name_template % args.surah
    elif args.slug:
        vid_name = 'athar-%03d-%s.mp4' % (args.surah, args.slug)
    else:
        vid_name = 'athar-juz-amma-%03d.mp4' % args.surah
    base = vid_name[:-len('.mp4')] if vid_name.endswith('.mp4') else vid_name
    plan = [(args.video, vid_name, 'video/mp4')]
    if args.verify and os.path.exists(args.verify):
        plan.append((args.verify, base + '.verify.json', 'application/json'))
    if args.timeline and os.path.exists(args.timeline):
        plan.append((args.timeline, base + '.timeline.json', 'application/json'))
    if args.vtt and os.path.exists(args.vtt):
        plan.append((args.vtt, base + '.vtt', 'text/vtt; charset=utf-8'))

    urls = []
    for path, name, ctype in plan:
        key = prefix + name
        try:
            with open(path, 'rb') as f:
                s3.put_object(Bucket=bucket, Key=key, Body=f, ContentType=ctype)
        except Exception as e:
            print('r2: upload failed for %s: %s' % (key, type(e).__name__), file=sys.stderr)
            print(str(e)[:400], file=sys.stderr)
            return 1
        base = os.environ.get('R2_PUBLIC_BASE', '').rstrip('/')
        if base:
            urls.append('%s/%s' % (base, key))
    print(urls[0] if urls else 'r2://%s/%s' % (bucket, prefix + plan[0][1]))
    return 0


if __name__ == '__main__':
    sys.exit(main())
