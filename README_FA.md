<div dir="rtl">

# بَیان

## پژوهش‌یار اسلامی چندزبانه با پاسخ‌های مستند و قابل‌ردیابی

بَیان یک سامانهٔ RAG منبع‌محور است که ابتدا شواهد مرتبط را از منابع بررسی‌شده بازیابی می‌کند و سپس پاسخ را همراه با ارجاع قابل‌ردیابی ارائه می‌دهد. این پروژه برای کاهش ادعاهای بدون پشتوانه، بازیابی مستقیم آیه و حدیث، کنترل سلامت استناد و خودداری از پاسخ قطعی در نبود شواهد کافی طراحی شده است.

نسخهٔ عملیاتی محلی که برای نمونه‌کار بررسی شده، شامل قرآن و صحیح بخاری با **۱۸٬۷۱۲ قطعه و ۱۸٬۷۱۲ embedding** بوده است. متن کامل منابع، دیتابیس، embeddingها، backupها و کلیدهای خصوصی عمداً در نسخهٔ عمومی GitHub قرار نگرفته‌اند.

> بَیان جایگزین عالم، مفتی، محقق یا نسخهٔ انتقادی معتبر نیست. وجود ارجاع به‌تنهایی صحت تفسیر مدل را تضمین نمی‌کند.

## فناوری‌ها

- Python 3.12 و FastAPI
- PostgreSQL 16، pgvector و SQLAlchemy
- BGE-M3 با بردار ۱۰۲۴بعدی
- Dense Search، Lexical Search و Reciprocal Rank Fusion
- Gemini 3.6 Flash برای برنامه‌ریزی جست‌وجو، رتبه‌بندی، تولید پاسخ و بررسی ادعا
- Ollama و `qwen3:4b-instruct` برای ترجمهٔ آفلاین
- Redis برای cache و rate limiting
- React، TypeScript، Vite و Nginx
- Docker Compose و Alembic

## قابلیت‌های تکمیل‌شده

- Backend و Frontend عملیاتی
- جست‌وجوی معنایی و واژگانی ترکیبی
- بازیابی مستقیم شماره آیه و حدیث
- اصلاح انتخاب حدیث در شماره‌های تکراری
- تولید پاسخ grounded و کنترل citation
- احراز هویت، نشست refresh، CSRF، API key و نقش مدیر
- مدیریت و بازبینی منابع
- ترجمه آفلاین با حفظ نشانگرهایی مثل `[1]`
- migration و backup ایمن
- health check، smoke test و ابزار ارزیابی آفلاین

## اجرای سریع در ویندوز

Docker Desktop را باز کن، سپس:

```powershell
Copy-Item .env.example .env
notepad .env
.\scripts\start.ps1
```

در `.env` کلید Gemini را وارد و رمزها و secretهای نمونه را تغییر بده. سپس سایت را باز کن:

```text
http://localhost:8080
```

وضعیت سلامت:

```powershell
Invoke-RestMethod http://localhost:8080/api/health/ready | ConvertTo-Json -Depth 8
```

ساخت مدیر:

```powershell
docker compose exec -e PYTHONPATH=/app backend `
  python scripts/create_admin.py `
  --username admin `
  --email "admin@example.com"
```

خاموش‌کردن امن:

```powershell
.\scripts\stop.ps1
```

از `docker compose down -v`، `docker volume prune` و `docker system prune --volumes` برای دیتابیس واقعی استفاده نکن.

## داده‌ها

فایل‌های نمونه فقط قالب ingestion را نشان می‌دهند و محتوای واقعی منابع را ندارند. برای ورود داده:

1. مجوز و منشأ منبع را بررسی کن.
2. فایل whitelist نمونه را کپی و metadata را کامل کن.
3. CSVها را در `data/raw_csv` قرار بده.
4. ingestion را اجرا کن.
5. وضعیت منبع را از `pending` به `reviewed` و سپس فقط پس از تطبیق انسانی به `verified` تغییر بده.

## وضعیت ارزیابی

ابزار محاسبهٔ Hit Rate و MRR وجود دارد، اما هنوز Golden Dataset بزرگ و داوری‌شده اجرا نشده است. بنابراین این مخزن هیچ عدد رسمی برای Recall@K، Precision@K، MRR، latency یا hallucination rate ادعا نمی‌کند.

## محدودیت‌ها

پوشش تأییدشده فعلی محدود به قرآن و صحیح بخاری است. کیفیت پاسخ مستقیماً به کیفیت متن، metadata، نسخه، وضعیت بازبینی و روش بازیابی وابسته است. هدف پروژه ارائهٔ شواهد قابل بررسی است، نه ادعای عصمت یا بی‌خطا بودن مدل.

## توسعه‌دهنده

**Monib Mohammadi Nik**  
GitHub: [@monibmn](https://github.com/monibmn)

کد اصلی تحت مجوز MIT منتشر شده است؛ مجوز متون و دیتاست‌ها مستقل است.

</div>
