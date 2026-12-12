# أثر — athar-quran-render

فيديو قرآن بأمر واحد على أي سيرفر Linux: سطر المصحف المطبوع نفسه، ترجمة إنجليزية، اسم القارئ، ولوجو أثر، وصوت من ملف تلاوة واحد. **ffmpeg + node + python بس، من غير أي متصفح.**

```
./athar-render --surah 108 --audio-url "<mp3>" --timeline-file timelines/108.json \
    --background "https://…/clip1.mp4,https://…/clip2.mp4" --out out/surah-108.mp4
```

## التشغيل على GitHub Actions

Workflow: `.github/workflows/render.yml`

- من **Actions → render → Run workflow** واختار:
  - `surahs`: أرقام سور مفصولة بمسافة (`108 103 112`) — كل سورة بتشتغل في job مستقل بالتوازي (حتى ٤ في نفس الوقت).
  - `size`: `16x9` أو `9x16`، و`crf`، و`chunk`.
- كل job بيطلع artifact اسمه `surah-<n>-<size>` (متاح ١٤ يوم).
- الصوت والتايم لاين لكل سورة بيتقروا من `surahs.json`.
- مفيش أي أسرار أو توكنات في الريبو: الـworkflow بياخد `contents: read` بس.

## التثبيت على سيرفر (Debian/Ubuntu)

```bash
sudo apt-get update
sudo apt-get install -y ffmpeg fonts-dejavu-core nodejs npm python3 python3-pip jq curl
sudo npm install -g n && sudo n 22
python3 -m pip install --user pillow fonttools brotli numpy
npm install --no-audit --no-fund
./athar-render --help
```

## خيارات الأمر

| خيار | الوظيفة |
|---|---|
| `--surah N` | رقم السورة (مطلوب) |
| `--background PATH,...` | فيديو أو صورة، ولو أكتر من واحد بيتبدل مشهد مع كل مجموعة آيات |
| `--audio-url URL` | ملف تلاوة واحد (mp3/wav) بدل تنزيل آية آية من everyayah |
| `--timeline-file PATH` | تايم لاين محسوب مسبقًا لنفس الملف الصوتي |
| `--size 16x9\|9x16` | 1920×1080 أو 1080×1920 |
| `--reciter SLUG` | اسم القارئ اللي بيتكتب على الشاشة (مثلاً `aaqib-azeez` → «عاقب عزيز») |
| `--translation NAME` | ترجمة alquran.cloud (`pickthall`, `sahih`, …) |
| `--crf`, `--fps`, `--chunk`, `--work`, `--keep` | جودة/سرعة/مجلدات العمل |

## إزاي بيتحسب التوقيت

مفيش ملفات توقيتات جاهزة للقارئ، فالحدود بتُشتق بخطوتين:

1. `bin/dtw_align.py` — محاذاة قسرية (DTW على بصمات صوتية) بين تسجيل القارئ وتسجيل مرجعي آية-آية (everyayah). المرجع بيستخدم للوقت بس ومش بيروح في الفيديو.
2. `bin/snap.py` — كل حد آية بيتزحلق على أقرب سكتة حقيقية في صوت القارئ.

`bin/align.py` بديل بيستخدم السكتات + نسبة طول نص كل آية (مناسب للسور القصيرة اللي فيها سكتات قليلة).
بعد أي حساب، `bin/verify.py` بيتأكد إن كل حد واقع على وقفة فعلية وإن كل بلوك نص ظاهر في الفريم — والأرقام بتتطبع، مش بتفترض.

## الملفات

```
athar-render            الأمر الرئيسي
bin/resolve.mjs         سطور المصحف (KFGQPC QPC-V4) + الترجمة
bin/cards.py            كروت الآيات (Pillow، خط صفحة المصحف نفسه)
bin/compose.py          التركيب (ffmpeg): خلفية متحركة + تعتيم + كروت + لوجو + صوت
bin/timeline.py         توقيتات من ملفات كل آية (everyayah)
bin/dtw_align.py        محاذاة قسرية لملف واحد متصل
bin/snap.py             ضبط الحدود على السكتات
bin/align.py            بديل: اختيار السكتات بالتناسب
bin/verify.py           فحص قبل التسليم
bin/logo_sweep.py       لمعة النور على اللوجو (masked by the badge alpha)
assets/                 اللوجو + الخطوط
timelines/              تايم لاينات محسوبة ومحفوظة
surahs.json             ملف كل سورة: رابط الصوت + التايم لاين
```

## الخلفيات والتراخيص

الكليبات المستخدمة في الـworkflow من Mixkit و Coverr:
- Mixkit Stock Video Free License — استخدام تجاري مجاني، النسب غير إلزامي.
- Coverr License — استخدام تجاري مجاني، مفيش نسب، ممنوع إعادة بيع الملفات الخام.

التلاوة: عاقب عزيز، رخصة CC0 (ملك عام) على ويكيميديا كومنز.
الخط: KFGQPC QPC-V4 عبر `@tlawat/mushaf-fonts-qpc-v4`. الترجمة: alquran.cloud (Pickthall).
