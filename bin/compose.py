#!/usr/bin/env python3
"""Composite cards + logo + recitation over a background — ffmpeg only, no browser.

  python3 bin/compose.py --data work/data.json --timeline work/timeline.json \
      --cards work/cards --size 16x9 --bg bg.mp4 --logo assets/logo-badge.png \
      --audio work/audio.wav --out out/video.mp4 --work work

Background may be an image (gets a slow ken-burns push) or a video (used as-is,
looped with a crossfade if it is shorter than the recitation).
"""
import argparse
import json
import os
import subprocess
import sys

PRESET = 'veryfast'
PLATE_PRESET = 'veryfast'
PLATE_CRF = 14
LUT = ''
SIZES = {'16x9': (1920, 1080), '9x16': (1080, 1920)}
# adaptive dim: frames darker than DIM_KNEE are left alone; above it the
# frame is multiplied down by DIM_SLOPE per luma step (255 = no change).
DIM_KNEE = 100
DIM_SLOPE = 1.15

LOGO = {'16x9': (132, 8, 8), '9x16': (132, 60, 60)}  # height, margin-right, margin-top
# the badge sits in the bottom-right corner, clear of the mushaf line above it
LOGO_BOTTOM = {'16x9': True, '9x16': False}
FADE = 0.25


def run(cmd, **kw):
    p = subprocess.run(cmd, capture_output=True, text=True, **kw)
    if p.returncode != 0:
        sys.stderr.write('compose: ffmpeg failed\n%s\n%s\n' % (' '.join(cmd), p.stderr[-3000:]))
        sys.exit(5)
    return p


def probe_duration(path):
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path],
        capture_output=True, text=True).stdout.strip()
    try:
        return float(out)
    except ValueError:
        return 0.0


def is_image(path):
    """True when the file is a still image (single frame), not a video."""
    out = subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'format=format_name', '-show_entries',
         'stream=codec_name,nb_frames', '-of', 'json', path],
        capture_output=True, text=True).stdout
    try:
        info = json.loads(out)
    except json.JSONDecodeError:
        return False
    streams = info.get('streams', [])
    if not streams:
        return False
    fmt = info.get('format', {}).get('format_name', '')
    if 'image2' in fmt or fmt.endswith('_pipe'):
        return True
    if streams[0].get('codec_name') in ('png', 'mjpeg', 'bmp', 'tiff', 'webp'):
        return True
    return streams[0].get('nb_frames') in ('1', 1)


def loop_plate(bg, dur, size, fps, work, tag, start=0.0, threads=None):
    """Make a motion plate from a still image (slow push-in), or a looping video clip."""
    w, h = size
    plate = os.path.join(work, 'plate-%s.mp4' % tag)
    frames = max(1, int(round(dur * fps)))
    if is_image(bg):
        vf = (
            'scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,'
            "zoompan=z='min(1.02+%.7f*on,1.09)':x='iw/2-(iw/zoom/2)+7*sin(on/95)':"
            "y='ih/2-(ih/zoom/2)-5*sin(on/140)':d=1:s=%dx%d:fps=%d"
        ) % (w, h, w, h, 0.07 / frames, w, h, fps)
        if LUT:
            vf += ',lut3d=file=%s' % LUT
        vf += ',format=yuv420p'
        cmd = ['ffmpeg', '-v', 'error', '-y', '-loop', '1', '-framerate', str(fps), '-t', '%.3f' % dur,
               '-i', bg, '-vf', vf, '-frames:v', str(frames), '-r', str(fps),
               '-c:v', 'libx264', '-preset', PRESET, '-crf', '18', '-pix_fmt', 'yuv420p', plate]
        run(cmd)
        return plate
    clip_dur = probe_duration(bg)
    if clip_dur <= 0:
        sys.exit('compose: cannot read background duration: %s' % bg)
    if clip_dur + 0.05 >= dur:
        vf = ('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d,'
              'eq=contrast=1.03:saturation=1.02,format=yuv420p') % (w, h, w, h, fps)
        offset = start % clip_dur
        cmd = ['ffmpeg', '-v', 'error', '-y', '-ss', '%.3f' % offset, '-t', '%.3f' % dur, '-i', bg, '-vf', vf,
               '-frames:v', str(frames), '-r', str(fps), '-c:v', 'libx264', '-preset', PLATE_PRESET,
               '-crf', str(PLATE_CRF), '-pix_fmt', 'yuv420p']
        if threads:
            cmd += ['-threads', str(threads)]
        cmd.append(plate)
        run(cmd)
        return plate
    # shorter clip: ping-pong loop (forward then reversed) so the seam is invisible
    vf = ('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d,'
          'eq=contrast=1.03:saturation=1.02') % (w, h, w, h, fps)
    if LUT:
        vf += ',lut3d=file=%s' % LUT
    vf += ',format=yuv420p'
    # The forward and reversed copies of the clip are the same for every chunk:
    # build them once per run and reuse them, instead of re-encoding the whole
    # clip for each chunk (that was most of the render time).
    import hashlib
    cache = os.path.join(work, '.plate-cache')
    os.makedirs(cache, exist_ok=True)
    key = hashlib.md5(('%s|%dx%d|%d' % (os.path.abspath(bg), w, h, fps)).encode()).hexdigest()[:12]
    fwd = os.path.join(cache, 'fwd-%s.mp4' % key)
    rev = os.path.join(cache, 'rev-%s.mp4' % key)
    if not (os.path.exists(fwd) and os.path.exists(rev)):
        run(['ffmpeg', '-v', 'error', '-y', '-i', bg, '-vf', vf, '-r', str(fps),
             '-c:v', 'libx264', '-preset', PRESET, '-crf', '18', '-pix_fmt', 'yuv420p', fwd])
        run(['ffmpeg', '-v', 'error', '-y', '-i', fwd, '-vf', 'reverse', '-r', str(fps),
             '-c:v', 'libx264', '-preset', PRESET, '-crf', '18', '-pix_fmt', 'yuv420p', rev])
    else:
        print('compose: reusing cached clip copies (%s)' % key)
    lst = os.path.join(work, 'loop-%s.txt' % tag)
    with open(lst, 'w') as f:
        while True:
            for p in (fwd, rev):
                f.write("file '%s'\n" % os.path.abspath(p))
            # cheap check: two passes of fwd+rev already exceed most short clips
            if 2 * (probe_duration(fwd) + probe_duration(rev)) * 2 >= dur + 2:
                break
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-t', '%.3f' % dur,
           '-r', str(fps), '-c:v', 'libx264', '-preset', PLATE_PRESET, '-crf', str(PLATE_CRF),
           '-pix_fmt', 'yuv420p']
    if threads:
        cmd += ['-threads', str(threads)]
    cmd.append(plate)
    run(cmd)
    return plate



def bg_plate(bg, size, fps, work, tag, threads=None):
    """Encode a background clip once, whole, and reuse it for every chunk.

    Each chunk then takes its slice from this one file with an input seek, so the
    background is encoded once per clip instead of once per chunk.
    """
    w, h = size
    plate = os.path.join(work, 'bgplate-%s.mp4' % tag)
    dur = probe_duration(plate) if os.path.exists(plate) else 0
    clip = probe_duration(bg)
    if dur and clip and abs(dur - clip) < 1.5:
        return plate, dur
    vf = ('scale=%d:%d:force_original_aspect_ratio=increase,crop=%d:%d,setsar=1,fps=%d,'
          'eq=contrast=1.03:saturation=1.02') % (w, h, w, h, fps)
    if LUT:
        vf += ',lut3d=file=%s' % LUT
    vf += ',format=yuv420p'
    cmd = ['ffmpeg', '-v', 'error', '-y', '-i', bg, '-vf', vf, '-r', str(fps),
           '-c:v', 'libx264', '-preset', PLATE_PRESET, '-crf', str(PLATE_CRF),
           '-pix_fmt', 'yuv420p']
    if threads:
        cmd += ['-threads', str(threads)]
    cmd.append(plate)
    run(cmd)
    return plate, probe_duration(plate)


def onset_after_pause(path, cut, back=1.2, hop=0.02, thr=0.02, rel=0.15):
    """The voice onset of the card that starts at `cut`.

    The reciter can begin the ayah before the cut, inside the silence that
    follows the basmala, so a search that opens at the cut only ever finds the
    cut itself. Walk back over that silence first and take the first audible
    frame after it — the same reading check-timing.py makes, so placement and
    check agree.
    """
    import numpy as np
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000',
                        '-f', 's16le', '-'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    raw = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(16000 * hop)
    frames = len(raw) // n
    if frames == 0:
        return None
    rms = np.sqrt((raw[:frames * n].reshape(frames, n) ** 2).mean(axis=1))
    t = np.arange(frames) * hop
    a0 = max(0.0, cut - back)
    m = (t >= a0) & (t < cut)
    seg = rms[m]
    if len(seg) == 0:
        return None
    if float(seg.min()) < 0.25 * max(1e-6, float(seg.max())):
        # there is a real silence in there: the voice starts after it
        k = int(np.argmax(seg <= 0.25 * float(seg.max())))
        start = k
        rest = rms[m][start:]
        if len(rest) == 0 or rest.max() <= thr:
            return None
        limit = max(thr, rel * float(rest.max()))
        return round(a0 + (start + int(np.argmax(rest > limit))) * hop, 3)
    return None


def audio_onsets(path, windows, thr=0.02, hop=0.02, rel=0.15):
    """First moment the recitation is actually audible inside each ayah window.

    The DTW cut lands where the previous ayah stopped, which is often a little
    before the reciter starts the next one, so a card that switches on the cut
    is on screen before the voice. Measure the voice instead.
    """
    import array
    import numpy as np
    p = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', '16000',
                        '-f', 's16le', '-'], capture_output=True)
    if p.returncode != 0 or not p.stdout:
        return None
    raw = np.frombuffer(p.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    n = int(16000 * hop)
    frames = len(raw) // n
    if frames == 0:
        return None
    rms = np.sqrt((raw[:frames * n].reshape(frames, n) ** 2).mean(axis=1))
    t = np.arange(frames) * hop
    onsets = []
    for s, e in windows:
        m = (t >= s) & (t < e)
        seg = rms[m]
        if len(seg) == 0 or seg.max() <= thr:
            onsets.append(None)
            continue
        # a fixed threshold mistakes the quiet tail of the previous ayah (or a
        # low breath) for the start of this one, so scale it to the window's own
        # loudness: a fifth of the peak clears the tail and still catches a soft
        # opening.
        limit = max(thr, rel * float(seg.max()))
        idx = int(np.argmax(seg > limit))
        onsets.append(round(s + idx * hop, 3))
    return onsets


def window_pauses(path, hop_ms=20, sr=16000, rel=0.06, min_sil=0.20):
    """(start, end) of every real silence in the recitation, for placing a split."""
    import numpy as np
    raw = subprocess.run(['ffmpeg', '-v', 'error', '-i', path, '-ac', '1', '-ar', str(sr),
                          '-f', 's16le', '-'], capture_output=True).stdout
    x = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
    hop = int(sr * hop_ms / 1000)
    n = len(x) // hop
    if n == 0:
        return []
    rms = np.sqrt((x[:n * hop].reshape(n, hop) ** 2).mean(axis=1))
    thr = max(0.008, rel * float(rms.max()))
    out, start = [], None
    for i, v in enumerate(rms > thr):
        if not v and start is None:
            start = i
        elif v and start is not None:
            out.append((start * hop_ms / 1000.0, i * hop_ms / 1000.0))
            start = None
    return [(s, e) for s, e in out if e - s >= min_sil]


def build_chunk(args, size, chunk, entries, fps, work, idx, bg, threads=None, plate=None, t0=None):
    """entries: [(card path, start, end), ...] in playing order."""
    w, h = size
    # the video always runs on the audio's own clock: a card that waits for its
    # voice must not shift the whole timeline, or every later card slides with it
    start = entries[0][1] if t0 is None else t0
    end = entries[-1][2]
    dur = end - start
    plate_seek = None
    if plate is not None and not is_image(bg):
        plate_seek = start % max(0.1, probe_duration(plate))
    if plate is None:
        plate = loop_plate(bg, dur, size, fps, work, '%02d' % idx, start, threads)

    from PIL import Image as _Image
    logo_px = _Image.open(args.logo).size

    head = ['ffmpeg', '-v', 'error', '-y']
    if plate_seek is not None:
        head += ['-ss', '%.3f' % plate_seek, '-stream_loop', '-1']
    cmd = head + ['-i', plate,
           '-loop', '1', '-framerate', str(fps), '-i', os.path.join(args.cards, 'scrim.png'),
           '-loop', '1', '-framerate', str(fps), '-i', args.logo]
    sweep_dir = os.path.join(work, 'logo-sweep')
    has_sweep = os.path.isdir(sweep_dir) and any(f.endswith('.png') for f in os.listdir(sweep_dir))
    if has_sweep:
        cmd += ['-stream_loop', '-1', '-framerate', str(fps), '-i', os.path.join(sweep_dir, '%03d.png')]
    for path, _s, _e in entries:
        cmd += ['-loop', '1', '-framerate', str(fps), '-i', path]

    # the fixed scrim cannot answer a bright sea and a dark forest at once: the
    # cream text and the translation drown on the bright scene and the dark one
    # needs no help. So the scrim stays for the logo corner, and a luma curve
    # dims the frame in proportion to its own brightness: nothing below the
    # knee, growing above it, never a flat wash.
    #
    # It is one curve on the luma, not a multiply blend: blending a frame with a
    # gray mask hands ffmpeg two different pixel formats, and it multiplies the
    # chroma planes by nothing — every frame came out green (2027-01-01).
    fc = ['[0:v]setsar=1[bg0]', '[bg0][1:v]overlay=0:0[bgflat]',
          "[bgflat]lutyuv=y='clip(val*(255-(val-%d)*%.2f)/255,0,255)',format=gbrp[bg]"
          % (DIM_KNEE, DIM_SLOPE)]
    last = 'bg'
    lh, lmr, lmt = LOGO[args.size]
    for n, (_p, s, e) in enumerate(entries):
        d = e - s
        off = s - start
        fade = min(FADE, d / 3.0)
        src = n + 3
        fc.append(
            '[%d:v]format=rgba,fade=t=in:st=0:d=%.2f:alpha=1,fade=t=out:st=%.2f:d=%.2f:alpha=1,'
            'setpts=PTS-STARTPTS+%.3f/TB[c%d]' % (src, fade, max(0.0, d - fade), fade, off, n))
        fc.append('[%s][c%d]overlay=0:0:eof_action=pass[v%d]' % (last, n, n))
        last = 'v%d' % n
    # أثر badge: native size, no distortion; a specular sweep crosses the badge
    # itself every few seconds (masked by the badge's own alpha).
    if has_sweep:
        fc.append('[2:v]scale=-1:%d,format=rgba[logoA]' % lh)
        fc.append('[%d:v]format=rgba[sweepA]' % (3 + len(entries)))
        fc.append('[logoA][sweepA]overlay=0:0:format=auto[logo]')
    else:
        fc.append("[2:v]scale=-1:%d,format=rgba,eq=brightness='0.045*sin(2*PI*t/5)'[logo]" % lh)
    # the badge asset may carry the channel name beside the badge (the surah
    # videos show «أثر» next to the logo); its right edge stays where the bare
    # badge's right edge was, so the name grows leftward into empty background.
    badge_w = int(lh * float(logo_px[0]) / float(logo_px[1]))
    logo_y = (h - lmt - lh) if LOGO_BOTTOM.get(args.size) else lmt
    fc.append('[%s][logo]overlay=%d:%d,format=yuv420p[vout]' % (last, w - lmr - badge_w, logo_y))

    out = os.path.join(work, 'chunk-%02d.mp4' % idx)
    frames = int(round(dur * fps))
    cmd += ['-filter_complex', ';'.join(fc), '-map', '[vout]', '-frames:v', str(frames), '-r', str(fps),
            '-c:v', 'libx264', '-preset', PRESET, '-crf', str(args.crf),
            '-profile:v', 'high', '-level', '4.1', '-pix_fmt', 'yuv420p']
    if threads:
        cmd += ['-threads', str(threads)]
    cmd.append(out)
    run(cmd)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--data', required=True)
    ap.add_argument('--timeline', required=True)
    ap.add_argument('--cards', required=True)
    ap.add_argument('--size', default='16x9', choices=sorted(SIZES))
    ap.add_argument('--bg', required=True)
    ap.add_argument('--logo', default='assets/logo-badge.png')
    ap.add_argument('--audio', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--work', default='work')
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--crf', type=int, default=19)
    ap.add_argument('--chunk', type=int, default=4)
    ap.add_argument('--preset', default='veryfast',
                    help='x264 preset for the plate and chunk encodes (veryfast default)')
    ap.add_argument('--keep-chunks', action='store_true')
    ap.add_argument('--lut', default='assets/luts/athar-soft.cube',
                    help='colour grade applied to the background only (.cube); '
                         'empty string turns the grade off')
    ap.add_argument('--no-lut', dest='lut', action='store_const', const='',
                    help='same as --lut ""')
    ap.add_argument('--cards-range', default='',
                    help='render only cards A:B (0-based, B exclusive) — a segment of '
                         'a long surah, written video-only so the segments can be '
                         'joined with a stream copy and one audio mux')
    ap.add_argument('--video-only', action='store_true',
                    help='write the video without muxing the recitation (segments)')
    ap.add_argument('--dry-run', action='store_true',
                    help='work out the card timings and write them, but encode nothing')
    ap.add_argument('--jobs', type=int, default=0,
                    help='chunks encoded at the same time (default: one per CPU core, max 4). '
                         'The final quality is unchanged: the same encoder settings, only the '
                         'scheduling changes.')
    # The timeline marks the start of the waqf; the card changes when the voice
    # comes back, which is what the viewer follows. Measured against the voice,
    # the cards land within a quarter of a second (034: +0.18, +0.25, -0.02).
    ap.add_argument('--onset-sync', dest='onset_sync', action='store_true', default=True,
                    help='change each card when the recitation actually starts (default)')
    ap.add_argument('--no-onset-sync', dest='onset_sync', action='store_false')
    ap.add_argument('--onset-lead', type=float, default=0.10,
                    help='seconds the card may appear before the voice')
    args = ap.parse_args()
    global LUT
    LUT = args.lut or ''
    if LUT:
        if not os.path.exists(LUT) and '://' not in LUT:
            sys.exit('compose: colour grade not found: %s' % LUT)
        print('compose: colour grade %s' % LUT)
    else:
        print('compose: colour grade off')

    data = json.load(open(args.data, encoding='utf-8'))
    tl = json.load(open(args.timeline, encoding='utf-8'))
    bounds = tl['bounds']
    count = data['ayahCount']
    if len(bounds) != count + 1:
        sys.exit('compose: timeline has %d bounds for %d ayahs' % (len(bounds), count))
    windows = [(bounds[i], bounds[i + 1]) for i in range(count)]
    size = SIZES[args.size]

    # playing order: the basmala (when the timeline gives it a window), then the ayahs
    entries = []
    basmala = tl.get('basmala')
    if basmala:
        path = os.path.join(args.cards, 'card-basmala.png')
        if not os.path.exists(path):
            sys.exit('compose: timeline has a basmala window but %s is missing' % path)
        if not (basmala[0] < windows[0][1] - 0.2 and basmala[1] <= windows[0][1] + 1e-6):
            sys.exit('compose: the basmala window %s does not fit in ayah 1 window %s'
                     % (basmala, windows[0]))
        entries.append((path, basmala[0], basmala[1]))
        if basmala[0] <= windows[0][0] + 1e-6:
            # this timeline keeps ayah 1's window starting at 0 and puts the
            # basmala inside it; ayah 1's card must start where the basmala ends,
            # or both cards are on screen for the whole basmala window.
            if basmala[1] >= windows[0][1] - 0.2:
                sys.exit('compose: the basmala window leaves no room for ayah 1 (%.2fs)'
                         % (windows[0][1] - basmala[1]))
            windows[0] = (basmala[1], windows[0][1])
    splits_path = os.path.join(args.cards, 'splits.json')
    splits = json.load(open(splits_path, encoding='utf-8')) if os.path.exists(splits_path) else {}
    pauses = None
    pair_after = set()
    for i in range(count):
        sp = splits.get(str(i + 1))
        if not sp:
            entries.append((os.path.join(args.cards, 'card-%03d.png' % i), windows[i][0], windows[i][1]))
            continue
        if pauses is None:
            pauses = window_pauses(args.audio)
        s, e = windows[i][0], windows[i][1]
        shares = sp.get('shares') or [0.5, 0.5]
        inside = [q for q in pauses if s + 0.4 < (q[0] + q[1]) / 2 < e - 0.4]
        cuts_t, ok = [], True
        for j in range(len(shares) - 1):
            target = s + shares[j] * (e - s)
            cut = min(inside, key=lambda q: abs((q[0] + q[1]) / 2 - target)) if inside else None
            if cut is None:
                ok = False
                break
            t = round((cut[0] + cut[1]) / 2, 3)
            if cuts_t and t <= cuts_t[-1]:
                ok = False
                break
            cuts_t.append(t)
        if not ok:
            sys.exit('compose: ayah %d requires %d cards but has insufficient distinct '
                     'pauses; provide reviewed segment timings rather than guessing or '
                     'omitting Quran text' % (i + 1, len(sp['cards'])))
        bounds = [s] + cuts_t + [e]
        first = len(entries)
        for j, name in enumerate(sp['cards']):
            entries.append((os.path.join(args.cards, name), bounds[j], bounds[j + 1]))
        for k in range(first, len(entries) - 1):
            pair_after.add(k)
        print('compose: ayah %d split into %d cards at %s (real pauses)'
              % (i + 1, len(sp['cards']), ', '.join('%.2fs' % t for t in cuts_t)))

    # the card changes when the reciter starts the ayah, not at the raw cut
    if args.onset_sync and len(entries) > 1:
        # The basmala card can outlast ayah 1's voice: the cut sits at the pause
        # after the basmala, but the reciter may already have started the ayah
        # inside that pause, so a search that begins at the cut only ever finds
        # the cut itself. Measure ayah 1 over a window that reaches back past it.
        # One window per CARD, not per ayah: a split ayah has two cards, and
        # measuring onsets per ayah put every card after it on the next ayah's
        # voice — one whole card late, which is how as-Saffat's and Sad's second
        # halves drifted (Sad: correct up to ayah 24, wrong from 25 on).
        measure = [(s0, e0) for _p, s0, e0 in entries]
        if basmala and measure:
            measure[0] = (max(0.0, measure[0][0] - 2.0), measure[0][1])
        onsets = audio_onsets(args.audio, measure)
        if onsets:
            moved = 0
            for k in range(len(entries) - 1, 0, -1):
                path, s0, e0 = entries[k]
                on = onsets[k] if k < len(onsets) else None
                if on is None:
                    continue
                if basmala and k == 1:
                    # the card fades in over FADE seconds, so it has to start
                    # FADE before the voice for the fade to be finished when the
                    # recitation starts, not after it. Read the voice the way
                    # check-timing.py does, back over the silence.
                    on = onset_after_pause(args.audio, s0) or on
                    # check-timing.py reads the START of the fade as the card
                    # being on screen, so a card placed FADE (0.25s) before the
                    # voice measures as a 0.26s lead and trips the 0.25s gate
                    # (62 and 66 did). Every other card starts onset_lead before
                    # its voice and lets the fade finish just inside the
                    # recitation; ayah 1 now does the same instead of leading by
                    # a whole fade.
                    start = round(on - args.onset_lead, 3)
                    lo = round(entries[0][1] + 1.5, 3)
                    if start < lo:
                        print('compose: ayah 1 voice starts only %.2fs after the basmala '
                              'cut; keeping %.1fs of basmala card' % (on - s0, lo - entries[0][1]))
                        start = min(lo, round(e0 - 0.4, 3))
                else:
                    start = min(max(on - args.onset_lead, s0 + 0.05), e0 - 0.4)
                if abs(start - s0) < 0.02:
                    continue
                entries[k] = (path, round(start, 3), e0)
                pp, ps, _pe = entries[k - 1]
                entries[k - 1] = (pp, ps, round(start, 3))
                moved += 1
            # the opening card (the basmala) has its own voice too: if it opens
            # before the reciter starts, it waits for the voice like every other
            # card instead of sitting on screen through the leading silence.
            p0, s0, e0 = entries[0]
            own = audio_onsets(args.audio, [(s0, e0)])
            if own and own[0] is not None and s0 < own[0] - args.onset_lead - 0.05:
                entries[0] = (p0, round(max(s0, own[0] - args.onset_lead), 3), e0)
                moved += 1
                print('compose: opening card waits for its own voice (%.2fs -> %.2fs)'
                      % (s0, entries[0][1]))
            print('compose: %d card changes moved onto the voice (lead %.2fs)'
                  % (moved, args.onset_lead))

    # --- timing report: every card, its own audio onset and the offset between
    # them. The onset is measured inside the ayah's own timeline window (or the
    # basmala's), so it does not depend on where the card was placed.
    own = []
    if basmala:
        own.append(audio_onsets(args.audio, [(basmala[0], basmala[1])])[0])
    for (s, e) in windows:
        own.append(audio_onsets(args.audio, [(s, e)])[0])
    rows = []
    for i, (path, s, e) in enumerate(entries):
        label = 'basmala' if (basmala and i == 0) else 'ayah %d' % (i + 1 - (1 if basmala else 0))
        on = own[i] if i < len(own) else None
        rows.append({
            'order': i + 1,
            'card': label,
            'card_start': round(s, 3),
            'card_end': round(e, 3),
            'card_duration': round(e - s, 3),
            'audio_onset': on,
            'offset': None if on is None else round(s - on, 3),
        })
    os.makedirs(args.work, exist_ok=True)
    timings_path = os.path.join(args.work, 'card-timings.json')
    json.dump({'surah': data.get('surah'), 'fps': args.fps, 'size': args.size,
               'lead': args.onset_lead, 'cards': rows},
              open(timings_path, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
    late = [r for r in rows if r['offset'] is not None and r['offset'] > 0.25]
    early = [r for r in rows if r['offset'] is not None and r['offset'] < -0.25]
    print('compose: %d cards, %d with the card more than 0.25s after the voice, '
          '%d more than 0.25s before -> %s' % (len(rows), len(late), len(early), timings_path))
    if args.dry_run:
        for r in rows[:12]:
            print('  %-8s start %7.2f  onset %s  offset %s  dur %.2f'
                  % (r['card'], r['card_start'], r['audio_onset'], r['offset'], r['card_duration']))
        return

    _first_card = 0
    if args.cards_range:
        a, _, z = args.cards_range.partition(':')
        a, z = int(a or 0), int(z or len(entries))
        entries = entries[a:z]
        _first_card = a
        if not entries:
            sys.exit('compose: --cards-range %s leaves no cards' % args.cards_range)
        print('compose: segment cards %d:%d -> %s' % (a, z, args.out))

    # the first chunk starts at its first card, not at 0: a card that waits for
    # its voice would otherwise leave the head of the video empty. The audio is
    # seeked by the same amount, so the file stays in sync.
    video_start = round(entries[0][1], 3)
    if video_start > 0:
        # the video now starts at the first card, so verify.py must read the
        # timeline on the video's own clock, not the audio's
        try:
            _tl = json.load(open(args.timeline, encoding='utf-8'))
            if 'bounds' in _tl:
                # nothing can start before the first frame of the video: the
                # first card is at 0 by definition, so clamp the shift there
                # (a negative bound made the .vtt start at -0:00.22).
                _tl['bounds'] = [max(0.0, round(b - video_start, 3)) for b in _tl['bounds']]
            if _tl.get('basmala'):
                _tl['basmala'] = [max(0.0, round(b - video_start, 3)) for b in _tl['basmala']]
            _tl['video_start'] = video_start
            json.dump(_tl, open(args.timeline, 'w', encoding='utf-8'), ensure_ascii=False, indent=1)
            print('compose: timeline moved onto the video clock (-%.3fs)' % video_start)
        except Exception as _e:
            print('compose: could not rewrite the timeline (%s)' % _e)
    os.makedirs(args.work, exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)

    bgs = [b for b in args.bg.split(',') if b.strip()]
    for b in bgs:
        if not os.path.exists(b) and '://' not in b:
            sys.exit('compose: background not found: %s' % b)
    parts = []
    i = 0
    while i < len(entries):
        take = args.chunk
        while i + take < len(entries) and (i + take - 1) in pair_after:
            take += 1
        parts.append((len(parts), entries[i:i + take]))
        i += take

    cores = os.cpu_count() or 1
    jobs = args.jobs or min(cores, 4, len(parts))
    jobs = max(1, min(jobs, len(parts)))
    threads = max(1, cores // jobs)
    print('compose: %d chunks over %d job(s), %d thread(s) each (%d cores)'
          % (len(parts), jobs, threads, cores))

    # One motion plate per background clip, long enough for the longest chunk,
    # shared by every chunk that uses that clip. Building a plate per chunk meant
    # encoding the same background eleven times for one surah.
    import time as _t0
    tp = _t0.time()
    plates = [None] * len(bgs)

    def make_plate(j):
        if is_image(bgs[j]):
            return j          # stills keep the per-chunk push-in plate
        plates[j], _d = bg_plate(bgs[j], size, args.fps, args.work, 'bg%d' % j, threads)
        return j

    if len(bgs) > 1 and jobs > 1:
        from concurrent.futures import ThreadPoolExecutor as _TP
        with _TP(max_workers=min(jobs, len(bgs))) as pool:
            list(pool.map(make_plate, range(len(bgs))))
    else:
        for j in range(len(bgs)):
            make_plate(j)
    print('compose: %d background clip(s) encoded once in %.0fs'
          % (sum(1 for p in plates if p), _t0.time() - tp))
    chunks = [None] * len(parts)
    import time as _time
    t0 = _time.time()

    def work(item):
        idx, part = item
        path = build_chunk(args, size, args.chunk, part, args.fps, args.work,
                           idx, bgs[idx % len(bgs)], threads, plates[idx % len(bgs)],
                           video_start if idx == 0 else None)
        print('compose: chunk %02d done — %d cards, %.2f-%.2fs (%.0fs elapsed)'
              % (idx, len(part), part[0][1], part[-1][2], _time.time() - t0))
        return idx, path

    if jobs == 1:
        for item in parts:
            idx, path = work(item)
            chunks[idx] = path
    else:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            for idx, path in pool.map(work, parts):
                chunks[idx] = path
    print('compose: all %d chunks encoded in %.0fs' % (len(chunks), _time.time() - t0))

    lst = os.path.join(args.work, 'chunks.txt')
    with open(lst, 'w') as f:
        for c in chunks:
            f.write("file '%s'\n" % os.path.abspath(c))
    video_only = os.path.join(args.work, 'video-only.mp4')
    run(['ffmpeg', '-v', 'error', '-y', '-f', 'concat', '-safe', '0', '-i', lst, '-c', 'copy', video_only])
    if args.video_only:
        import shutil
        shutil.move(video_only, args.out)
    else:
        run(['ffmpeg', '-v', 'error', '-y', '-i', video_only,
             '-ss', '%.3f' % video_start, '-i', args.audio,
             '-map', '0:v', '-map', '1:a', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-ar', '48000',
             '-movflags', '+faststart', '-shortest', args.out])
    if not args.keep_chunks:
        for c in chunks:
            os.remove(c)
    print('compose: %s (%.1fs, %dx%d)' % (args.out, probe_duration(args.out), size[0], size[1]))


if __name__ == '__main__':
    main()
