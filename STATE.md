# STATE — رواية ابن جماز عن أبي جعفر (المعصراوي)

المستودع: mahmoud01090723076-max/masrawi-ibnjammaz-64kbps-ayat
المصدر: archive.org/almasrawi-qiraat-ibnjammaz — 604 صفحة، 1,091,580,193 بايت، 30.17 ساعة.

## المراحل
1. تنزيل الصفحات → /downloads/jp/jammaz_NNN.mp3 (رابط السيرفر المباشر ia903103 + فحص الحجم مقابل metadata).
2. تفريغ: faster-whisper base beam1 cpu_threads=1 → /tmp/asr_jammaz_NNN.json (+ نسخة /downloads/asr).
3. فحص الفجوات (gapaudit3.py): فجوة > 2.5ث + طاقة > −42dB + تفريغ معزول بـ≥2 كلمة ناقصة = عيب.
4. البناء سورة سورة: build2.py → gates.py → verdict.py (نسبة قصير/طويل + بوابة أول ملف في كل صفحة) → push.
5. بوابة التسليم: deliverygate.py على شجرة المستودع.

## أدوات
- /downloads/state/run.py — المشغّل (BUDGET ثانية، ATTEMPTS محاولات، ONLY سور محددة).
- /downloads/state/workstate.py — يرفع الكود + كاش التفريغ على فرع workstate.
- /downloads/state/dl1.sh، dl_all.sh — التنزيل المتوازي المتحقق.
- /downloads/asr_bulk.py — التفريغ (ASR_MODEL/ASR_BEAM/ASR_PAGES/ASR_FORCE).
- التوكن: /home/sandbox/.vault/github-token-2ddc96/password + /tmp/askpass.sh (يتعملوا من جديد بعد أي reset).

## سجل التشغيل
- 04:13 بدء. المستودع اتعمل (public). 001 اترفعت (كوميت da7dfc9).
- 04:20 صفحة 001 اترقّت لـsmall (base beam1 كان بيبلع «اهدنا الصراط» في 001006).
- 04:36 سورة 002 PASS وارتفعت (287 ملف + بسملة، تغطية 99.7%، كوميت a5c6e3d4). إشارة مراجعة واحدة: 002001 «الم» (نسبة طويلة، مستثناة).
- قاعدة اتحسمت: حكم «النص سليم» بيتاخد من تفريغ الصفحة (سياق) مش من التفريغ المعزول بـbase (بيرجّع نص مكسّر لملفات قصيرة)؛ والحدود بتتأكد بنافذة الماستر (vwin2) على أول كلمتين.
