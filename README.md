# أثر — athar-quran-render

فيديو سورة كاملة بأمر واحد: سطر المصحف المطبوع نفسه، ترجمة إنجليزية، اسم القارئ، ولوجو أثر بلمعة نور، وخلفية فيديو حقيقية بتتحرك. **ffmpeg + node + python بس**، من غير متصفح ولا رندر رسومات.

بيشتغل على أي لينكس، وعلى Colab، وعلى GitHub Actions.

**المخرجات أفقية 16:9 (1920×1080).** كل سور جزء عم أطول من ٣ دقايق، فمش شورتس، ومفيش نسخة عمودية في الإنتاج.

---

## ١. المشروع بيعمل إيه

بياخد رقم سورة + ملف صوت تلاوة واحد، ويطلع MP4 جاهز:

1. بيجيب سطور الصفحة من خط مصحف المدينة (KFGQPC QPC-V4) — **رسم مطبوع، مش صورة صفحة مقصوصة**.
2. بيجيب ترجمة الآيات من alquran.cloud.
3. بيحدّد بداية ونهاية كل آية في الصوت (تايم لاين).
4. بيرسم كارت لكل آية: سطر المصحف + الترجمة + سطر اسم القارئ + لوجو أثر.
5. بيركّب على خلفية فيديو متحركة مع تعتيم، وبينزّل اللوجو بلمعة نور بتعدي عليه كل ٦–٨ ثواني.
6. بيطلع MP4 (h264 + aac).

---

## ٢. المتطلبات

| الحاجة | النسخة | ملاحظة |
|---|---|---|
| ffmpeg / ffprobe | 6.x أو أحدث | لازم يكون فيه libx264 |
| node | 20 أو أحدث | 22 و24 مجرّبين |
| python | 3.10+ | 3.12 مجرّب |
| python libs | `pillow fonttools brotli numpy` | بينزّلها لوحده أول مرة، بس الأفضل تنزّلها بنفسك |
| خطوط | `fonts-dejavu-core` | لسطر الترجمة |
| خط المصحف | `@tlawat/mushaf-fonts-qpc-v4` | بيتنزّل مع `npm install` |
| curl، jq | أي نسخة | jq مستخدم في الـworkflow بس |

خط المصحف بييجي من npm مع `npm install`، مش لازم تحمّله بإيدك.

---

## ٣. تثبيت سريع (لينكس / أوبنتو)

```bash
git clone https://github.com/msma839/athar-quran-render.git
cd athar-quran-render
sudo apt-get update && sudo apt-get install -y ffmpeg python3-venv jq curl fonts-dejavu-core
python3 -m venv .venv && . .venv/bin/activate
pip install -q pillow fonttools brotli numpy
npm install --no-audit --no-fund
chmod +x athar-render
```

لو مش عايز venv، استخدم `pip install --user` أو `--break-system-packages`.

---

## ٤. الأمر الأساسي

```bash
./athar-render --surah 108 --reciter aaqib-azeez \
  --audio-url "https://upload.wikimedia.org/wikipedia/commons/9/91/Chapter_108%2C_Al-Kawthar_%28Murattal%29_-_Recitation_of_the_Holy_Qur%27an.mp3" \
  --timeline-file timelines/108.json \
  --background "https://cdn.coverr.co/videos/coverr-trees-in-the-misty-forest-442/1080p.mp4" \
  --size 16x9 --out out/surah-108.mp4
```

---

## ٥. كل الخيارات

| الخيار | المعنى | الافتراضي |
|---|---|---|
| `--surah N` | رقم السورة (1–114) | **مطلوب** |
| `--background PATH,...` | خلفية: فيديو (mp4/webm/mov) أو صورة (jpg/png). مسارات محلية أو روابط `http(s)` — الروابط بتتنزّل لوحدها. لو أكتر من واحدة مفصولة بفاصلة، المشهد بيتغير مع كل مجموعة آيات | **مطلوب** |
| `--out PATH` | مكان الـMP4 الناتج | **مطلوب** |
| `--reciter SLUG` | القارئ: بيحدّد اسم القارئ المكتوب على الشاشة، ومجلد التلاوة على everyayah لو مفيش `--audio-url` | `abdulbasit` |
| `--audio-url URL` | ملف تلاوة واحد للسورة كلها (mp3/wav/m4a/ogg) بدل تنزيل آية آية | فاضي |
| `--timeline-file PATH` | تايم لاين محسوب مسبقًا لنفس الملف الصوتي (JSON فيه `bounds`) | فاضي |
| `--size 16x9\|9x16` | `16x9` = 1920×1080 أفقي. ده مقاس أثر: كل سور الجزء أطول من ٣ دقايق فمش شورتس، فمفيش نسخة عمودية | `16x9` |
| `--translation NAME` | ترجمة alquran.cloud: `pickthall`, `sahih`, `arberry`, `yusufali`… | `pickthall` |
| `--crf N` | جودة x264، أقل = أحسن وأكبر | `19` |
| `--fps N` | عدد الفريمات في الثانية | `30` |
| `--chunk N` | عدد الآيات في كل مقطع ترميز (encode pass) — رفع الرقم أسرع على ماكينة قوية | `4` |
| `--work DIR` | مجلد الشغل المؤقت | `./work` |
| `--surah-file PATH` | ملف بيانات سورة (`surahs/NNN.json`). لو موجود بيتستخدم تلقائيًا بدل تنزيل النص والمحاذاة | `surahs/NNN.json` لو موجود |
| `--no-basmala` | ميعرضش البسملة قبل الآية ١ | البسملة بتتعرض |
| `--keep` | يخلي الملفات الوسيطة (كروت، مقاطع) للمراجعة | مقفول |

### أسماء القراء الجاهزة

| slug | القارئ |
|---|---|
| `abdulbasit` | عبد الباسط عبد الصمد (مرتل) |
| `abdulbasit-mujawwad` | عبد الباسط عبد الصمد (مجود) |
| `alafasy` | مشاري راشد العفاسي |
| `husary` | محمود خليل الحصري |
| `minshawy` | محمد صديق المنشاوي |
| `sudais` | عبد الرحمن السديس |
| `shuraym` | سعود الشريم |
| `ajamy` | أحمد بن علي العجمي |
| `ghamadi` | سعد الغامدي |
| `maher` | ماهر المعيقلي |
| `aaqib-azeez` | عاقب عزيز (CC0 — الصوت من ويكيميديا كومنز عبر `--audio-url`) |

أي مجلد تاني على everyayah يشتغل: اكتب اسم المجلد زي ما هو في `--reciter`.

---

## ٦. التوقيتات

### سور عندها تايم لاين محفوظ في `timelines/`

`78` (النبأ)، `79` (النازعات)، `80` (عبس)، `81` (التكوير)، `108` (الكوثر).

دي محسوبة لنفس ملف صوت عاقب عزيز الموجود في `surahs.json`. لو غيّرت الملف الصوتي، التايم لاين بتاعها مبقاش صالح — لازم تحسب واحد جديد.

### البسملة

تقريبًا كل تسجيل بيبدأ ببسملة، وهي مش جزء من نص أي آية. عشان كده الأداة بتدّيها **كارت لوحدها ومدتها لوحدها** قبل الآية ١:

- سورة ١ البسملة فيها آية ١، وسورة ٩ ملهاش بسملة — الاتنين بيتسابوا زي ما هما.
- لو التايم لاين محفوظ من قبل ومفيهوش بسملة، الأداة بتحسب مدتها من أول سكتة بعد بداية التلاوة وتضيفها (شرطها: سكتة ٠٫٤٥ ثانية على الأقل، ومدة معقولة ٢٫٥–١٤ ثانية). لو ملقيتش، بتكتب التايم لاين زي ما هو وبتقول إنها ملقيتش — مش بتخترع حاجة.
- رسم البسملة من خط أسماء السور بتاع مجمع الملك فهد (نفس خط المصحف)، مش مرسومة بإيد ولا بخط تاني.
- تقدر تقفلها بـ`--no-basmala`.
- سكربت مستقل: `python3 bin/basmala.py --audio ch.mp3 --timeline timelines/79.json --surah 79 --out timelines/79.json`

### ملف بيانات كل سورة (`surahs/NNN.json` + `NNN.srt`)

كل سورة ليها ملف واحد فيه كل حاجة: النص، الترجمة، التوقيتات، المصادر. الرندر بيقراه بدل ما يحسب كل حاجة من الأول، فتقدر تعدّل ترجمة أو تضيف تفسير وتعيد الرندر من غير أي محاذاة.

```json
{
  "schema": "athar-surah/1",
  "surah": 108,
  "name": {"ar": "الكوثر", "en": "Al-Kawthar"},
  "ayah_count": 3,
  "audio": {"url": "https://…mp3", "duration": 26.645, "source": "Wikimedia Commons",
            "license": "CC0-1.0", "license_url": "https://creativecommons.org/publicdomain/zero/1.0/"},
  "reciter": {"slug": "aaqib-azeez", "label": "عاقب عزيز", "license": "CC0-1.0"},
  "text": {"mushaf": "KFGQPC QPC-V4 (1441H)", "translation": {"edition": "en.pickthall", "name": "pickthall"}},
  "basmala": {"start": 0.0, "end": 7.48, "type": "pause"},
  "ayahs": [
    {"number": 1, "start": 7.48, "end": 15.71, "duration": 8.23,
     "start_type": "pause", "start_pause": 1.78,
     "end_type": "pause", "end_pause": 1.04,
     "arabic": "إِنَّآ أَعْطَيْنَٰكَ ٱلْكَوْثَرَ",
     "translation": "Lo! We have given thee Abundance;",
     "mushaf": [{"page": 602, "line": 14}]}
  ],
  "lines": [ /* سطور المصحف بأكواد الحروف، عشان الكروت ترسم بدون إنترنت */ ],
  "timing": {"method": "…", "total": 26.645, "pause_threshold_db": -30, "pause_min_seconds": 0.2},
  "sources": ["التلاوة: عاقب عزيز — CC0، ويكيميديا كومنز", "…"]
}
```

**كل حد توقيت ليه نوع:**

| `start_type` / `end_type` | معناه |
|---|---|
| `pause` | الحد واقع جوه سكتة حقيقية في التلاوة، و`start_pause`/`end_pause` فيها طول السكتة بالثواني |
| `estimated` | مفيش سكتة عند النقطة دي، فالحد اتحسب بالتقدير (نسبة طول نص الآية) — راجعه قبل النشر |

`NNN.srt` هو نفس التوقيتات بصيغة ترجمة عادية: سطر عربي وسطر إنجليزي لكل آية، والبسملة أول cue. بيتفتح في أي برنامج ترجمة ويتعدل بسهولة.

**لو عدّلت الملف:** عدّل `translation` أو `arabic` أو التوقيتات، وبعدها:

```bash
./athar-render --surah 108 --background clip.mp4 --size 16x9 --out out/surah-108.mp4
```

الأمر بيلاقي `surahs/108.json` لوحده ويستخدمه. لو عايز تتجاهله: `--surah-file ""` مش مدعوم، بس انقل الملف بره المجلد أو سمّه حاجة تانية.

**توليد الملفات من جديد:**

```bash
python3 bin/make_surah_files.py --art <مجلد فيه artifacts الرندر> --audio-dir <مجلد الأصوات>
```

### إزاي يتعمل تايم لاين لسورة جديدة

**الطريقة الأدق — محاذاة قسرية (DTW) ضد تسجيل مرجعي آية-آية:**

```bash
# 1) نزّل تلاوة السورة (ملف واحد) + تسجيل مرجعي آية-آية (everyayah) للسورة نفسها
# 2) احسب حدود الآيات في التسجيل المرجعي (bin/timeline.py بيعمل كده من ملفات كل آية)
python3 bin/timeline.py --dir work/audio/79 --surah 79 --count 46 --lead 0.25 --out work/ref-79.json

# 3) حاذي تسجيل القارئ على المرجع، وخد الحدود الناتجة
python3 bin/dtw_align.py work/recitation.mp3 work/ref-79.mp3 work/ref-79.json work/cuts-79.json

# 4) زحلق كل حد على أقرب سكتة حقيقية في صوت القارئ
python3 bin/snap.py --audio work/recitation.mp3 --timeline work/cuts-79.json --out timelines/79.json
```

بعدها ضيف السورة في `surahs.json`:

```json
"79": { "audio": "https://…mp3", "timeline": "timelines/79.json" }
```

**طريقة تانية أسرع (مناسبة للسور القصيرة اللي فيها سكتات كتير):** سيب `--timeline-file` فاضي. الأمر بيستخدم `bin/align.py` اللي بيختار السكتات اللي تناسب نسبة طول نص كل آية.

شكل ملف التايم لاين:

```json
{ "bounds": [0.0, 15.71, 20.61, 26.645], "total": 26.645 }
```

`bounds` فيه `عدد الآيات + 1` رقم: بداية كل آية، وآخر رقم = نهاية الصوت. لو العدد غلط، `compose.py` بيقف ويقولك.

---

## ٧. الخلفيات

- بتتحط كمسار محلي أو رابط، وأكتر من واحدة بفاصلة: `--background a.mp4,b.mp4,c.jpg`. المشهد بيتغير مع كل مجموعة آيات، فالفيديو الطويل مبيبقاش فيه كليب واحد مكرر.
- الـworkflow بيلفّ على ٣ مجموعات خلفيات حسب رقم السورة (`SURAH % 3`) عشان فيديوهين ورا بعض ميبقوش نفس المشهد.
- الخلفيات المستخدمة حاليًا ومنها: Mixkit («Milky way seen at night» وغيره) وCoverr («Trees in the misty forest»، «The ocean»، «Pink desert»).

### التراخيص المسموحة

| المصدر | الترخيص | النسب |
|---|---|---|
| Mixkit Stock Video Free License | استخدام تجاري مجاني | غير إلزامي |
| Coverr License | استخدام تجاري مجاني | غير مطلوب، وممنوع إعادة بيع الملفات الخام |
| Pexels / Pixabay | مجاني تجاري | غير مطلوب |

**ممنوع:** أي كليب مش واضح ترخيصه، أو من موقع تنزيل «مجاني» بيطلب اشتراك، أو كليب فيه ناس/رموز دينية/موسيقى.

كل كليب بيتسجل مصدره ورخصته في ملاحظات المشروع (`surahs.json` / README) — ده شرط، مش اختيار.

---

## ٨. اللوجو واللمعة

- اللوجو هو ملف القناة نفسه: `assets/logo-badge.png` (خلفية سودا اتحوّلت لشفافية من درجة الإضاءة).
- **ممنوع** يتعاد رسمه أو يتولّد أو يتكبّر. بيظهر بحجمه الأصلي.
- اللمعة: `bin/logo_sweep.py` — شريط نور ناعم بيعدي على شكل اللوجو نفسه (مقصوص بالـalpha بتاعه)، من غير أي تغيير في شكله.

```bash
python3 bin/logo_sweep.py --logo assets/logo-badge.png --out work/logo-sweep \
  --period 7 --duration 0.55 --strength 0.85 --band 0.55 --fps 30
```

| الخيار | المعنى | الافتراضي |
|---|---|---|
| `--period` | كل كام ثانية تعدي لمعة | `7` |
| `--duration` | طول اللمعة بالثواني | `0.55` |
| `--strength` | قوة الإضاءة | `0.85` |
| `--band` | عرض شريط النور | `0.55` |

`compose.py` بينادي السكربت ده لوحده، فمش محتاج تشغله بإيدك إلا لو عايز تجرّب إعدادات.

---

## ٩. التشغيل على سيرفر لينكس

```bash
./athar-render --surah 78 --reciter aaqib-azeez \
  --audio-url "<رابط mp3>" --timeline-file timelines/78.json \
  --background "clip1.mp4,clip2.mp4" --size 16x9 --out out/surah-78.mp4
```

الزمن التقريبي: حوالي **٥ أضعاف طول الفيديو** على ماكينة عادية (سورة ٤–٥ دقايق ≈ ٢٠ دقيقة). الـ`--chunk 8` بينزّل الزمن شوية على ماكينة قوية.

## ١٠. التشغيل على Colab

```python
!apt-get -qq install -y ffmpeg fonts-dejavu-core
!git clone https://github.com/msma839/athar-quran-render.git
%cd athar-quran-render
!pip install -q pillow fonttools brotli numpy
!npm install --no-audit --no-fund
!chmod +x athar-render
!./athar-render --surah 108 --reciter aaqib-azeez \
  --audio-url "https://upload.wikimedia.org/wikipedia/commons/9/91/Chapter_108%2C_Al-Kawthar_%28Murattal%29_-_Recitation_of_the_Holy_Qur%27an.mp3" \
  --timeline-file timelines/108.json \
  --background "https://cdn.coverr.co/videos/coverr-trees-in-the-misty-forest-442/1080p.mp4" \
  --size 16x9 --out out/surah-108.mp4
from google.colab import files; files.download('out/surah-108.mp4')
```

## ١١. التشغيل على GitHub Actions

Workflow: `.github/workflows/render.yml`

من **Actions → render → Run workflow**:

- `surahs`: أرقام سور مفصولة بمسافة، مثال `108 103 112` — كل سورة في job مستقل، وحتى ٤ سور بالتوازي.
- `size`: `16x9` (1920×1080) — ده المقاس المستخدم.
- `crf`: الجودة (23 هو المستخدم في إنتاج الجزء).
- `chunk`: عدد الآيات في مقطع الترميز.

كل job بيعمل الفحص (`bin/verify.py`) وبيفشل لو الفحص وقع، وبيطلع artifact اسمه `surah-<n>-<size>` فيه: الـMP4 + `data.json` + `timeline.json` + `verify.json` (متاح ١٤ يوم).

الريبو مفيهوش أي سر أو توكن، والـworkflow صلاحيته `contents: read` بس.

---

## ١٢. قواعد الجودة (إلزامية)

1. **النص من خط مصحف المدينة** (`@tlawat/mushaf-fonts-qpc-v4` + `@tlawat/remotion-mushaf-line`). ممنوع صورة صفحة مصحف مقصوصة، وممنوع إعادة رسم الحروف أو استخدام خط «عثماني» بديل.
2. **اسم القارئ على الشاشة لازم يطابق الصوت فعلًا.** لو الصوت مش بتاعه، غيّر الاسم مش الصوت.
3. **ممنوع أي فيديو يتسلّم من غير فحص التوقيتات.** شغّل `bin/verify.py` واقرا الأرقام.
4. **اللوجو هو ملف القناة نفسه**، من غير رسم ولا تكبير.
5. **كل خلفية مسجّل مصدرها ورخصتها.**

---

## ١٣. الفحص قبل التسليم

```bash
python3 bin/verify.py --video out/surah-108.mp4 --data work/data.json \
  --timeline work/timeline.json --cards work/cards --logo assets/logo-badge.png \
  --size 16x9 --json out/verify.json
```

بيتأكد إن:

- كارت كل آية موجود وفيه حبر (مش فاضي).
- الفريم في نص مدة كل آية فيه سطر المصحف + سطر الترجمة + سطر القارئ + اللوجو.
- كل آية ورقمها مختلفين عن اللي بعدها (مفيش كارت واقف أو مكرر).
- كل وقفة تلاوة (onset) واقعة جوه نافذة الآية بتاعتها.

الخروج بكود 0 = كله سليم. أي فشل بيتطبع بالتفصيل، والـ`verify.json` فيه الأرقام.

---

## ١٤. لو حصلت مشكلة

| العرض | السبب | الحل |
|---|---|---|
| `background not found` | مسار غلط أو لينك مش راضي ينزّل | جرّب المسار المحلي، أو اتأكد إن اللينك بيفتح في المتصفح |
| `timeline has N bounds for M ayahs` | تايم لاين مش بتاع نفس الملف الصوتي | احسب تايم لاين جديد للسورة |
| الكارت فاضي أو النص مقطوع | خط المصحف مش متسطّب | `npm install` تاني، واتأكد من `node_modules/@tlawat/mushaf-fonts-qpc-v4/fonts` |
| أول آية بتتأخر شوية | تسجيل القارئ بيبدأ ببسملة مش موجودة في نص السورة | طبيعي في السور القصيرة، والفحص بيقيسه — بلّغ بيه |
| الرندر بطيء جدًا | ماكينة قليلة الأنوية | زوّد `--chunk`، أو شغّله على Actions |

---

## ١٥. الملفات

```
athar-render            الأمر الرئيسي
bin/resolve.mjs         سطور المصحف (QPC-V4) + الترجمة
bin/cards.py            كروت الآيات (Pillow، خط صفحة المصحف نفسه)
bin/compose.py          التركيب: خلفية + تعتيم + كروت + لوجو + صوت
bin/timeline.py         تايم لاين من ملفات كل آية (everyayah)
bin/dtw_align.py        محاذاة قسرية لملف واحد متصل
bin/snap.py             ضبط الحدود على السكتات الحقيقية
bin/align.py            بديل: اختيار السكتات بالتناسب مع طول النص
bin/verify.py           الفحص قبل التسليم
bin/basmala.py          مدة البسملة قبل الآية ١
bin/surahfile.py        بناء surahs/NNN.json + NNN.srt
bin/fromfile.py         قراءة ملف السورة بدل حساب كل حاجة
bin/make_surah_files.py توليد ملفات كل السور من artifacts الرندر
bin/logo_sweep.py       لمعة النور على اللوجو
assets/                 اللوجو + خطوط الترجمة
surahs/                 ملف بيانات كل سورة (JSON) + التوقيتات (SRT)
timelines/              تايم لاينات محسوبة ومحفوظة
surahs.json             لكل سورة: رابط الصوت + التايم لاين
```

---

التلاوة: عاقب عزيز — رخصة CC0 (ملك عام)، ويكيميديا كومنز. الترجمة: alquran.cloud (Pickthall). خط المصحف: KFGQPC QPC-V4.
