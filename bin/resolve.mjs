// Build the render data for a surah: printed-mushaf lines (KFGQPC QPC-V4 word glyphs),
// per-ayah fragments, and the English translation.
//
//   node bin/resolve.mjs --surah 112 --translation pickthall --out work/data.json
//
// No browser is involved: getMushafLines() is pure data.

import {getMushafLine, getMushafLines} from '@tlawat/remotion-mushaf-line';
import fs from 'node:fs';
import path from 'node:path';

function parseArgs(argv) {
  const a = {};
  for (let i = 0; i < argv.length; i++) {
    if (argv[i].startsWith('--')) {
      const k = argv[i].slice(2);
      const v = argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : 'true';
      a[k] = v;
    }
  }
  return a;
}

const args = parseArgs(process.argv.slice(2));
const surah = Number(args.surah);
const translation = args.translation || 'pickthall';
const out = args.out || 'work/data.json';
if (!surah) {
  console.error('resolve: --surah is required');
  process.exit(2);
}

const url = `https://api.alquran.cloud/v1/surah/${surah}/en.${translation}`;
const res = await fetch(url);
if (!res.ok) {
  console.error(`resolve: translation fetch failed (${res.status}) ${url}`);
  process.exit(3);
}
const payload = await res.json();
if (payload.code !== 200 || !payload.data) {
  console.error(`resolve: unexpected translation payload: ${JSON.stringify(payload).slice(0, 200)}`);
  process.exit(3);
}
const ayahCount = payload.data.numberOfAyahs;
const translations = new Map(payload.data.ayahs.map((a) => [a.numberInSurah, a.text]));

const lines = await getMushafLines({
  surah,
  fromAyah: 1,
  toAyah: ayahCount,
  slice: true,
  theme: 'plain',
});

// Keep only what the card renderer needs: the page/line identity and the word glyphs.
const slimLines = lines.map((l) => ({
  page: l.page,
  line: l.line,
  fontFamily: l.fontFamily,
  words: l.words.map((w) => ({ayah: w.ayah, kind: w.kind, text: w.text})),
}));

const ayahs = [];
for (let n = 1; n <= ayahCount; n++) {
  const fragments = slimLines
    .filter((l) => l.words.some((w) => w.ayah === n))
    .map((l) => ({page: l.page, line: l.line}));
  if (fragments.length === 0) {
    console.error(`resolve: no mushaf line found for ayah ${n}`);
    process.exit(4);
  }
  ayahs.push({ayah: n, translation: translations.get(n) || '', fragments});
}

// The basmala is printed above every surah except 1 (where it is ayah 1) and 9
// (which has none). It belongs to no ayah's text, so the renderer shows it on a
// card of its own — the glyph comes from QUL's surah-name font, exactly as the
// mushaf prints it, and is never redrawn. Every published surah uses this same
// line, so the basmala looks identical across the whole juz.
const BASMALA_GLYPH = '\uFCAA\uFCAB\uFCAE\uFCB4';
const basmala =
  surah === 1 || surah === 9
    ? null
    : {text: BASMALA_GLYPH, fontFamily: 'mushaf-surah-names-v4', fontFile: 'surah_names.woff2'};

fs.mkdirSync(path.dirname(out), {recursive: true});
fs.writeFileSync(
  out,
  JSON.stringify({surah, ayahCount, translation, basmala, lines: slimLines, ayahs}, null, 1),
);
console.log(
  `resolve: surah ${surah} — ${ayahCount} ayahs, ${slimLines.length} mushaf lines, ` +
    `pages ${[...new Set(slimLines.map((l) => l.page))].join(',')} -> ${out}`,
);
