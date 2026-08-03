<div dir="rtl">

# بارگذاری مخزن در GitHub

نام پیشنهادی مخزن:

```text
bayan-islamic-rag
```

## روش خط فرمان

در پوشهٔ پروژه:

```powershell
git init
git branch -M main
git add .
git status
git commit -m "feat: publish Bayan v7.1.1 portfolio release"
git remote add origin https://github.com/monibmn/bayan-islamic-rag.git
git push -u origin main
```

پیش از `git add .` این بررسی را اجرا کن:

```powershell
python scripts/check_public_repo.py
```

خروجی باید موفق باشد. فایل `.env`، دیتابیس، backup، دیتاست کامل، مدل‌ها و cache را به GitHub اضافه نکن.

## تنظیمات پیشنهادی مخزن

- Description: `Citation-grounded multilingual Islamic RAG assistant built with FastAPI, PostgreSQL, pgvector, BGE-M3, Gemini and React.`
- Topics: `rag`, `fastapi`, `pgvector`, `postgresql`, `bge-m3`, `gemini`, `react`, `nlp`, `arabic-nlp`, `persian-nlp`, `docker`
- Default branch: `main`
- Issues: فعال
- Discussions: اختیاری
- Secret scanning و Dependabot alerts: فعال

پس از اولین push، badge مربوط به CI در README با نام همین مخزن کار خواهد کرد.

</div>
