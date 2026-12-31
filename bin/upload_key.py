#!/usr/bin/env python3
"""Upload one local file to Cloudflare R2 at an exact key.

  python3 bin/upload_key.py --path out/036.zip --key surah-data/036.zip

Same credentials as bin/upload_r2.py (R2_ACCOUNT_ID, R2_BUCKET,
R2_ACCESS_KEY_ID, R2_SECRET_ACCESS_KEY). Prints the public URL when
R2_PUBLIC_BASE is set. Keys and secrets are never printed.
"""
import argparse
import mimetypes
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--path', required=True)
    ap.add_argument('--key', required=True)
    ap.add_argument('--content-type', default='')
    args = ap.parse_args()

    need = ['R2_ACCOUNT_ID', 'R2_BUCKET', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY']
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        print('r2: missing env: %s' % ', '.join(missing), file=sys.stderr)
        return 2
    if not os.path.exists(args.path):
        print('r2: no such file %s' % args.path, file=sys.stderr)
        return 2

    import boto3
    from botocore.config import Config

    endpoint = 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID']
    s3 = boto3.client('s3', endpoint_url=endpoint,
                      aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
                      aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
                      config=Config(signature_version='s3v4', retries={'max_attempts': 3}))
    ctype = args.content_type or mimetypes.guess_type(args.path)[0] or 'application/octet-stream'
    s3.upload_file(args.path, os.environ['R2_BUCKET'], args.key,
                   ExtraArgs={'ContentType': ctype})
    base = os.environ.get('R2_PUBLIC_BASE', '').rstrip('/')
    print('%s%s' % (base + '/', args.key) if base else args.key)
    return 0


if __name__ == '__main__':
    sys.exit(main())
