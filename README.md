# DTI Screening Platform

منصة احترافية لفحص تفاعل الدواء مع البروتين (Drug–Target Interaction).

**المرحلة الحالية: طبقة البيانات مع تنبؤ يعتمد على ChEMBL.**  
الواجهة والـ API تعرضان مركبات وبروتينات وسجلات نشاط ChEMBL مع إمكانية التنبؤ بالمركبات الأقرب للارتباط بناءً على بيانات pChEMBL الحقيقية.

## المميزات

- **Backend احترافي**: FastAPI مع SQLite عبر وحدة sqlite3
- **Frontend حديث**: React + Vite مع تصميم عصري
- **قاعدة بيانات**: SQLite مع دعم CSV و Excel
- **API**: FastAPI مع توثيق اختياري، مخفي افتراضيًا في إعداد النشر
- **تنبؤ DTI**: يعتمد على بيانات ChEMBL الحقيقية (pChEMBL values)
- **قاعدة أوسع**: بروتينات بشرية متعددة مع UniProt وPDB وعمليات التصفية والتحليل نفسها

## توسيع قاعدة البروتينات من ChEMBL

بعد مراجعة مرجع مشروع الذكاء الاصطناعي لتصميم الأدوية، تم اعتماد مصادر البيانات
المذكورة فيه مثل ChEMBL وUniProt وPDB. للاستيراد الإضافي بدون حذف البيانات الحالية:

```powershell
cd "d:\IT project\dti-platform\backend"
py -3 scripts/import_chembl_api.py --targets 100 --activities 25
```

`--targets` يحدد عدد البروتينات البشرية، و`--activities` يحدد أعلى حد من سجلات
النشاط لكل بروتين. يتم توصيل معرفات PDB وUniProt والـFASTA من الخدمات العامة
الموثوقة. تمت تجزئة البروتينات من حالة EGFR وحيدة إلى قاعدة تحتوي على 100 بروتين.

### تسجيل إصدار ChEMBL وتاريخ التنزيل

قاعدة `backend/data/dti.db` الحالية مفيهاش إصدار ChEMBL ولا تاريخ تنزيل مسجّلين،
فالـ API بيرجّع `Not available (not recorded)`. لتسجيلهم، حط القيم الحقيقية
(من ملاحظات إصدار ChEMBL للملف اللي اتنزّل فعلًا) في ملف `.env`:

```
CHEMBL_VERSION=
CHEMBL_DOWNLOAD_DATE=        # بصيغة YYYY-MM-DD
```

- مع Docker Compose: ملف `.env` في جذر المشروع.
- مع `python run.py` من داخل `backend/`: ملف `backend/.env` (الإعدادات بتقرا `.env` من مجلد التشغيل).

القيم بتظهر في `GET /api/evidence` (`dataset.release` و`dataset.download_date`)
وفي `GET /api/report/target/{target_id}` (`provenance`). سيبها فاضية لو مش معروفة.

## التشغيل

### المتطلبات

- Python 3.10+ (‎3.15.2 هو الإصدار المستخدم في التطوير والـ CI وصورة Docker)
- Node.js 18+
- pip و npm

### 1) إعداد الباك اند

```powershell
cd "d:\IT project\dti-platform\backend"

# تثبيت المكتبات
pip install -r requirements.txt
# أو للتطوير والاختبارات: pip install -r requirements-dev.txt

# استيراد البيانات — تخطَّ الخطوة دي لو backend\data\dti.db موجودة.
# تحذير: ‎--reset بيحذف dti.db بالكامل قبل الاستيراد. القاعدة المرفوعة
# مع المشروع فيها بيانات ChEMBL مستوردة؛ متشغّلهاش غير لو عايز تبدأ من الصفر.
py -3 scripts\import_chembl.py --reset

# تشغيل السيرفر
$env:SESSION_COOKIE_SECURE="false" # تطوير محلي عبر HTTP فقط
$env:API_DOCS_ENABLED="true" # اختياري للتطوير
py -3 run.py
```

الاستيراد يقرأ ملف CSV أو Excel في `d:\IT project\`. الناتج: `backend\data\dti.db`.
قاعدة البيانات الحالية `backend\data\dti.db` ستُرفع مع المشروع؛ ملفات SQLite
المؤقتة (`-shm` و`-wal`) لا تُرفع.

- API: http://127.0.0.1:8000
- التوثيق: http://127.0.0.1:8000/docs (فعّل `API_DOCS_ENABLED=true` في بيئة التطوير)
- الصحة: http://127.0.0.1:8000/health
- صحة المنتج وإصداراته: http://127.0.0.1:8000/api/health

### 2) إعداد الفرونت اند

```powershell
cd "d:\IT project\dti-platform\frontend"

# تثبيت المكتبات
npm install

# تشغيل السيرفر
npm run dev
```

الموقع: http://127.0.0.1:5173. يستخدم Vite الوكيل المحلي لتمرير `/api` إلى الباك اند.

### 3) النشر باستخدام Docker Compose

1. انسخ `.env.example` إلى `.env`.
2. المثال مضبوط على `SESSION_COOKIE_SECURE=true` للنشر عبر HTTPS؛ وجّه HTTPS إلى المنفذ 8080 عبر وكيل TLS موثوق وعدّل `CORS_ORIGINS` إلى أصل الموقع الفعلي. للتجربة المحلية عبر HTTP فقط، غيّر القيمة إلى `false`.
3. شغّل:

```powershell
docker compose up --build -d
```

4. افتح `http://localhost:8080` محليًا. صفحة الحساب تتيح التسجيل والدخول؛ واجهات تصفح ChEMBL تبقى عامة، ومسار الحساب فقط يتطلب جلسة. الجلسات تنتهي بعد 8 ساعات افتراضيًا.
5. افحص الجاهزية من `http://localhost:8080/api/health`. `/docs` و`/redoc` مخفيان افتراضيًا؛ لا تفعّلهما إلا في بيئة تطوير موثوقة عبر `API_DOCS_ENABLED=true`.

حدود الطلب الافتراضية 120 طلبًا في الدقيقة لكل عنوان IP، و5 محاولات دخول/تسجيل في الدقيقة. التخزين محلي داخل عملية واحدة؛ شغّل نسخة واحدة من الباك اند، إذ لا يوجد مخزن مشترك للحدود بين النسخ.

### النسخ الاحتياطي والاستعادة

ينشئ السكربت نسخة متناسقة أثناء عمل SQLite، ويتحقق من سلامتها، ويحذف النسخ الأقدم من حد الاحتفاظ:

```powershell
docker compose exec backend python scripts/backup_sqlite.py --keep 7
```

تُحفظ النسخ في `backend/backups`. للاستعادة: أوقف الخدمة `docker compose stop backend`، احتفظ بنسخة من `backend/data/dti.db` الحالية، انسخ النسخة المطلوبة من `backend/backups` إلى `backend/data/dti.db`، ثم شغّل `docker compose start backend`. تحقّق بعد ذلك من `/api/health` وسجلات الخدمة.

### 4) استخدام الملف المنفرد (اختياري)

يمكنك استخدام `d:\IT project\files\dti-website.html` مباشرة في المتصفح بدون إعداد.

## الـ APIs

| المسار | الوظيفة |
|---|---|
| `GET /health` | فحص صحة السيرفر |
| `GET /api/health` | حالة الخدمة وإصدار التطبيق ومعادلة الثقة |
| `POST /api/auth/register` | تسجيل مستخدم جديد |
| `POST /api/auth/login` | بدء جلسة محدودة الصلاحية |
| `POST /api/auth/logout` | إلغاء الجلسة الحالية |
| `GET /api/account/me` | بيانات الحساب؛ يتطلب جلسة |
| `GET /api/stats` | إحصائيات الجداول |
| `GET /api/compounds` | بحث وترقيم صفحات للمركبات |
| `GET /api/compounds/{chembl_id}` | تفاصيل مركب |
| `GET /api/proteins` | قائمة البروتينات |
| `GET /api/proteins/{chembl_id}` | تفاصيل بروتين + FASTA |
| `GET /api/proteins/{chembl_id}/top-ligands` | أعلى pChEMBL لكل مركب |
| `GET /api/activities` | سجلات النشاط مع فلاتر |
| `POST /api/predict` | تنبؤ المركبات الأقرب للارتباط |
| `POST /api/batch-predict` | فحص دفعة من المركبات الموجودة في ChEMBL |
| `POST /api/admet` | ميزة Tox21 الاختيارية؛ معطلة افتراضيًا، وتتطلب تفعيل `ENABLE_TOX21` وتوفر RDKit وPyTorch وملف النموذج |
| `GET /api/evidence` | تغطية البيانات وجودة الدليل والقيود |
| `GET /api/model/status` | حالة مكونات التشغيل |
| `POST /api/batch-predict` | فحص دفعة من معرفات/أسماء/SMILES مركبات موجودة |
| `GET /api/features` | أعلام الميزات الاختيارية |

تُجزّأ كلمات المرور باستخدام Argon2id، وتُخزَّن بصمات رموز الجلسات بدل الرموز نفسها. لا تتضمن هذه المرحلة استعادة كلمة المرور أو التحقق من البريد أو مساحة عمل خاصة؛ لا تُرفع بيانات شركات أو مركّبات خاصة.

ميزة Tox21 معطلة افتراضيًا (`ENABLE_TOX21=false`) ولا تظهر في الواجهة عند إيقافها. عند تفعيلها يدويًا، يوضح `GET /api/features` ما إذا كان النموذج واعتماداته متاحة فعليًا. درجاتها غير معايرة ولا تمثل ملف ADMET كاملًا أو نتيجة سريرية.

## صفحات متقدمة

| المسار | الوظيفة |
|---|---|
| `/predict` | فحص بروتين وحفظ الجلسات ومقارنة النتائج وتصدير CSV/PDF |
| `/evidence` | Evidence & Model Card مع معايير الاختبار وجودة البيانات |

## هيكل المشروع

```
dti-platform/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI app (كل الـ routes متعرّفة هنا)
│   │   ├── config.py        # الإعدادات (pydantic-settings)
│   │   ├── db.py            # اتصال SQLite (sqlite3)
│   │   ├── core/security.py # تشفير كلمات المرور
│   │   └── services/        # chemistry, dti_baseline, evidence_confidence, target_reporting
│   ├── scripts/             # استيراد ChEMBL، التدريب، النسخ الاحتياطي
│   ├── tests/               # اختبارات pytest
│   ├── data/dti.db          # قاعدة SQLite
│   ├── models/              # نماذج مدرّبة (joblib / pt) ومقاييسها
│   ├── requirements.txt
│   ├── requirements-dev.txt # + pytest و httpx2
│   └── run.py
├── frontend/
│   ├── src/
│   │   ├── pages/           # Overview, Targets, Compounds, Bioactivity, Screening, Admet, Evaluation, ApiReference
│   │   ├── components/      # Shell, Viewer, ui, Icons, ...
│   │   ├── api.js           # API client
│   │   └── i18n.jsx
│   ├── package.json
│   └── vite.config.js
├── pipeline/Makefile        # make curate / make test
├── src/                     # خط بيانات Davis (fetch, clean, baselines, evaluation)
├── data/                    # بيانات Davis الخام والمعالجة
├── reports/                 # مخرجات src/
└── docs/
```

التفاصيل الكاملة في `PROJECT_STRUCTURE.md`.

## ملاحظات

- المشروع يعتمد على بيانات ChEMBL الحقيقية
- التنبؤ يعتمد على pChEMBL values (ليس ML أو docking)
- يمكن إضافة طبقة ML/Docking لاحقاً فوق هذا الهيكل
