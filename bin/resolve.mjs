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
// card of its own. The glyphs come from the mushaf itself: page 1 line 2 prints
// the Fatiha's basmala with its long stretched kashida filling the whole line,
// which reads as one run-on sweep on a card, so take the four words as An-Naml
// 27:30 prints them — same page font, normal word spacing, no kashida, no ayah
// medallion, nothing redrawn. Fall back to the Fatiha line if that ever changes.
async function basmalaWords() {
  const naml = await getMushafLine({mushafId: 'qpc-v4', page: 379, line: 10, theme: 'plain'});
  const words = naml.words.filter((w) => w.ayah === 30 && w.kind === 'word');
  if (words.length === 4) {
    return {text: words.map((w) => w.text).join(''), page: naml.page};
  }
  const fatiha = await getMushafLine({mushafId: 'qpc-v4', page: 1, line: 2, theme: 'plain'});
  return {
    text: fatiha.words.filter((w) => w.kind === 'word').map((w) => w.text).join(''),
    page: fatiha.page,
  };
}
const basmala =
  surah === 1 || surah === 9
    ? null
    : await (async () => {
        const {text, page} = await basmalaWords();
        return {text, fontFamily: `mushaf-qpc-v4-p${page}`, fontFile: `p${page}.woff2`, page};
      })();

fs.mkdirSync(path.dirname(out), {recursive: true});
fs.writeFileSync(
  out,
  JSON.stringify({surah, ayahCount, translation, basmala, lines: slimLines, ayahs}, null, 1),
);
console.log(
  `resolve: surah ${surah} — ${ayahCount} ayahs, ${slimLines.length} mushaf lines, ` +
    `pages ${[...new Set(slimLines.map((l) => l.page))].join(',')} -> ${out}`,
);
