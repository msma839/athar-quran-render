#!/usr/bin/env python3
"""Upload one description file next to its surah on R2.

  python3 bin/upload_desc.py --surah 70 --file out/desc-070.md --prefix juz-29 --slug al-maarij
"""
import argparse
import json
import os
import sys


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--surah', type=int, required=True)
    ap.add_argument('--file', required=True)
    ap.add_argument('--slug', required=True)
    ap.add_argument('--prefix', default='juz-29')
    a = ap.parse_args()

    need = ['R2_ACCOUNT_ID', 'R2_BUCKET', 'R2_ACCESS_KEY_ID', 'R2_SECRET_ACCESS_KEY']
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        print('r2: missing env: %s' % ', '.join(missing), file=sys.stderr)
        return 2

    import boto3
    from botocore.config import Config
    endpoint = 'https://%s.r2.cloudflarestorage.com' % os.environ['R2_ACCOUNT_ID']
    s3 = boto3.client('s3', endpoint_url=endpoint,
                      aws_access_key_id=os.environ['R2_ACCESS_KEY_ID'],
                      aws_secret_access_key=os.environ['R2_SECRET_ACCESS_KEY'],
                      region_name='auto', config=Config(signature_version='s3v4'))
    prefix = (a.prefix or '').strip('/')
    key = ('%s/' % prefix if prefix else '') + 'athar-%03d-%s.md' % (a.surah, a.slug)
    s3.upload_file(a.file, os.environ['R2_BUCKET'], key,
                   ExtraArgs={'ContentType': 'text/markdown; charset=utf-8'})
    base = os.environ.get('R2_PUBLIC_BASE', '').rstrip('/')
    print('%s%s' % (base + '/' if base else '', key))


if __name__ == '__main__':
    sys.exit(main())
