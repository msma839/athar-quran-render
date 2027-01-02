# Independent CI renderer proof: Al-Baqarah 104–112

No credentials, publication step, user data, private paths, or mutable project
settings. Use current approved main `bin/cards.py` and `bin/compose.py` (input
fixture records their SHA256; fail rather than silently using changed renderer).

From repository root, after `npm ci`, with FFmpeg/FFprobe and Python dependencies
Pillow FontTools Brotli NumPy available:

```
OPENBLAS_NUM_THREADS=1 python3 <fixture-dir>/run-fixture.py --jobs 2 --threads 2 --out out/baqarah-ci-010
```

Fetches publicly licensed CC0 Aaqib Azeez original recording and Mixkit stock
moon background. No music. Full source MP3 and decoded exact 44.1k PCM slice are
verified against audited SHA256. Explicit 11 card intervals for verses 104–112,
no automatic proportional splitting. Expected video 7093 frames at 30fps
1920x1080, CRF 22, veryfast H.264/AAC. Original Quran text, QPC v4 Tajweed,
Pickthall English and same approved logo. Only moon background in this test;
style/geometry/audio and canonical sequence unchanged.

Artifact must include `baqarah-104-112-body.mp4`,
`athar-surah-002-104-112-1080p-review.mp4`, `athar-surah-002-104-112-timings.json`,
`verify.json`, `check-pages.json`, `check-timing.json`, `audio-integrity.json`,
`part-010-104-112/card-timings.json`, caption SRT/VTT, and rendered `cards/*.png`
if needed for audit. Do NOT upload source MP3/huge background artifact. GitHub CI
success is not deployment or publication. Parent independently checks returned
master against the exact locally audited source before accepting the batch.
