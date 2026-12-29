#!/usr/bin/env python3
"""Open a surah file with its own 3-second ident card instead of closing it with one.

  python3 bin/card-first.py --video out/surah-074-16x9-cc.mp4 --ident out/ident-074.mp4 \
      --vtt out/athar-juz-amma-74.vtt --timeline work/surah-74/timeline.json \
      --verify out/verify-74.json --outdir out2 --name 074

The card is prepended with a stream copy (no re-encode) and everything measured
from the start of the file moves by the card's own duration: the caption cues and
the timeline bounds. The recitation never moves relative to its video, so the file
stays in sync.
"""
import argparse
import json
import os
import re
import subprocess
import sys

TS = re.compile(r'^(\d+):(\d\d):(\d\d)\.(\d{3})$')


def probe(path):
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries',
         'stream=codec_type,codec_name,width,height,pix_fmt,r_frame_rate,sample_rate,channels'
         ':format=duration', '-of', 'json', path], capture_output=True, text=True)
    if out.returncode != 0:
        sys.exit('card-first: cannot probe %s: %s' % (path, out.stderr.strip()[-400:]))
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
        sys.exit('card-first: %s has no video+audio pair (v=%s a=%s)' % (path, v, a))
    return v, a


def dur(info):
    return float(info.get('format', {}).get('duration') or 0)


def to_sec(t):
    m = TS.match(t.strip())
    if not m:
        sys.exit('card-first: bad timestamp %r' % t)
    h, mi, s, ms = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000.0


def fmt(sec):
    ms = int(round(sec * 1000))
    h, ms = divmod(ms, 3600000)
    mi, ms = divmod(ms, 60000)
    s, ms = divmod(ms, 1000)
    return '%02d:%02d:%02d.%03d' % (h, mi, s, ms)


def shift_vtt(text, delta):
    out = []
    for line in text.splitlines():
        if '-->' in line:
            a, b = [p.strip() for p in line.split('-->')]
            out.append('%s --> %s' % (fmt(to_sec(a) + delta), fmt(to_sec(b) + delta)))
        else:
            out.append(line)
    return '\n'.join(out) + '\n'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--video', required=True)
    ap.add_argument('--ident', required=True)
    ap.add_argument('--vtt')
    ap.add_argument('--timeline')
    ap.add_argument('--verify')
    ap.add_argument('--outdir', required=True)
    ap.add_argument('--name', required=True, help='e.g. 074 - names the outputs')
    ap.add_argument('--embed-subs', action='store_true',
                    help='mux the shifted captions into the file as a soft subtitle track')
    a = ap.parse_args()

    vi, ii = probe(a.video), probe(a.ident)
    if layout(vi, a.video) != layout(ii, a.ident):
        sys.exit('card-first: ident and video layouts differ; a copy concat would drift')
    card = round(dur(ii), 3)
    # the composed video may already start at the first card's own start (compose
    # waits for the voice), so what the file needs is the ident minus that head.
    head = 0.0
    if a.timeline:
        _ct = os.path.join(os.path.dirname(os.path.abspath(a.timeline)), 'card-timings.json')
        try:
            _rows = json.load(open(_ct, encoding='utf-8')).get('cards') or []
            if _rows:
                head = float(_rows[0].get('card_start') or 0.0)
        except Exception:
            head = 0.0
    shift = round(card, 3)  # compose already put the timeline on the video clock
    print('card-first: ident %.3fs, head %.3fs -> shift %.3fs' % (card, head, shift))
    total = round(dur(vi) + card, 3)

    os.makedirs(a.outdir, exist_ok=True)
    video = os.path.join(a.outdir, 'surah-%s-card-first.mp4' % a.name)
    lst = os.path.join(a.outdir, 'concat-%s.txt' % a.name)
    with open(lst, 'w') as f:
        for p in (a.ident, a.video):
            f.write("file '%s'\n" % os.path.abspath(p))
    r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0',
                        '-i', lst, '-c', 'copy', '-movflags', '+faststart', video])
    if r.returncode != 0:
        sys.exit('card-first: concat failed')
    got = round(dur(probe(video)), 3)
    if abs(got - total) > 0.4:
        sys.exit('card-first: joined %.3fs but expected %.3fs' % (got, total))
    os.remove(lst)

    vtt_out = None
    if a.vtt:
        with open(a.vtt, encoding='utf-8') as f:
            text = f.read()
        vtt_out = os.path.join(a.outdir, 'athar-juz-amma-%s.vtt' % a.name.lstrip('0'))
        with open(vtt_out, 'w', encoding='utf-8') as f:
            f.write(shift_vtt(text, shift))
        print('vtt', vtt_out)

    if a.embed_subs and vtt_out:
        muxed = os.path.join(a.outdir, 'surah-%s-card-first-subs.mp4' % a.name)
        r = subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', video, '-i', vtt_out,
                            '-map', '0', '-map', '1', '-c', 'copy', '-c:s', 'mov_text',
                            '-metadata:s:s:0', 'language=ara', '-metadata:s:s:0', 'title=Arabic',
                            '-movflags', '+faststart', muxed])
        if r.returncode != 0:
            sys.exit('card-first: muxing the captions failed')
        os.replace(muxed, video)
        print('subs embedded')

    if a.timeline:
        tl = json.load(open(a.timeline, encoding='utf-8'))
        if 'bounds' in tl:
            tl['bounds'] = [round(b + shift, 3) for b in tl['bounds']]
        if 'basmala' in tl:
            tl['basmala'] = [round(b + shift, 3) for b in tl['basmala']]
            if head > 0:
                # the basmala card sits at the ident's end, not at its planned start
                tl['basmala'][0] = round(card, 3)
        tl['card_first'] = {'duration': card, 'shift': shift}
        p = os.path.join(a.outdir, 'timeline-%s.json' % a.name)
        json.dump(tl, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('timeline', p)

    if a.verify:
        v = json.load(open(a.verify, encoding='utf-8'))
        v['card_first'] = {'duration': card, 'shift_applied_to': ['vtt', 'timeline']}
        v['duration_with_card'] = got
        v.setdefault('notes', []).append(
            'card first: the surah opens with its 3s ident; captions and timeline are shifted by %.3fs' % card)
        p = os.path.join(a.outdir, 'verify-%s.json' % a.name)
        json.dump(v, open(p, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
        print('verify', p)

    print('video %s duration %.3f card %.3f' % (video, got, card))


if __name__ == '__main__':
    main()
