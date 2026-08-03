from __future__ import annotations

import re
from dataclasses import dataclass

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.retrieval.text_normalization import normalize_query
from typing import Any

RetrievedChunk = Any

_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_HADITH_RE = re.compile(r"(?:حدیث|حديث)\s*(?:شماره|رقم)?\s*([0-9۰-۹٠-٩]{1,8})", re.IGNORECASE)
_NUMERIC_VERSE_RE = re.compile(r"\b([0-9۰-۹٠-٩]{1,3})\s*[:/]\s*([0-9۰-۹٠-٩]{1,3})\b")
_AYAH_FIRST_RE = re.compile(
    r"(?:آیه|ايه|آية)\s*([0-9۰-۹٠-٩]{1,3}).{0,35}?(?:سوره|سورة)\s+([^\d،,.؟?\n]{2,40})",
    re.IGNORECASE,
)
_SURAH_FIRST_RE = re.compile(
    r"(?:سوره|سورة)\s+([^\d،,.؟?\n]{2,40}).{0,35}?(?:آیه|ايه|آية)\s*([0-9۰-۹٠-٩]{1,3})",
    re.IGNORECASE,
)

_SURAH_NAMES = [
    "الفاتحه","البقره","آل عمران","النساء","المائده","الانعام","الاعراف","الانفال",
    "التوبه","یونس","هود","یوسف","الرعد","ابراهیم","الحجر","النحل","الاسراء","الکهف",
    "مریم","طه","الانبیاء","الحج","المؤمنون","النور","الفرقان","الشعراء","النمل",
    "القصص","العنکبوت","الروم","لقمان","السجده","الاحزاب","سبأ","فاطر","یس","الصافات",
    "ص","الزمر","غافر","فصلت","الشوری","الزخرف","الدخان","الجاثیه","الاحقاف","محمد",
    "الفتح","الحجرات","ق","الذاریات","الطور","النجم","القمر","الرحمن","الواقعه",
    "الحدید","المجادله","الحشر","الممتحنه","الصف","الجمعه","المنافقون","التغابن",
    "الطلاق","التحریم","الملک","القلم","الحاقه","المعارج","نوح","الجن","المزمل",
    "المدثر","القیامه","الانسان","المرسلات","النبأ","النازعات","عبس","التکویر",
    "الانفطار","المطففین","الانشقاق","البروج","الطارق","الاعلی","الغاشیه","الفجر",
    "البلد","الشمس","اللیل","الضحی","الشرح","التین","العلق","القدر","البینه",
    "الزلزله","العادیات","القارعه","التکاثر","العصر","الهمزه","الفیل","قریش",
    "الماعون","الکوثر","الکافرون","النصر","المسد","الاخلاص","الفلق","الناس",
]
_SURAH_ALIASES = {
    normalize_query(name): index for index, name in enumerate(_SURAH_NAMES, start=1)
}
_SURAH_ALIASES.update({
    "فاتحه": 1, "حمد": 1, "توبه": 9, "برائه": 9, "اسرا": 17,
    "بنی اسرائیل": 17, "انبیاء": 21, "مومنون": 23, "شعرا": 26,
    "سبا": 34, "یاسین": 36, "شورا": 42, "جاثیه": 45, "احقاف": 46,
    "ذاریات": 51, "واقعه": 56, "مجادله": 58, "ممتحنه": 60,
    "جمعه": 62, "منافقون": 63, "تحریم": 66, "ملک": 67, "قیامه": 75,
    "انسان": 76, "نبا": 78, "تکویر": 81, "انفطار": 82, "مطففین": 83,
    "انشقاق": 84, "اعلی": 87, "ضحی": 93, "شرح": 94, "بینه": 98,
    "زلزله": 99, "عادیات": 100, "قارعه": 101, "تکاثر": 102, "همزه": 104,
    "فیل": 105, "ماعون": 107, "کوثر": 108, "کافرون": 109, "اخلاص": 112,
})


@dataclass(slots=True)
class ExactCitationResult:
    answer: str
    chunk: RetrievedChunk


def _number(value: str) -> int:
    return int(value.translate(_DIGITS))


def _surah_number(raw_name: str) -> int | None:
    clean = normalize_query(raw_name)
    clean = re.sub(r"\b(?:سوره|سورة)\b", "", clean).strip()
    for alias, number in sorted(_SURAH_ALIASES.items(), key=lambda item: len(item[0]), reverse=True):
        if clean == alias or clean.startswith(alias + " "):
            return number
    return None


def parse_quran_reference(question: str) -> tuple[int, int] | None:
    normalized = normalize_query(question)
    numeric = _NUMERIC_VERSE_RE.search(question)
    if numeric and any(marker in normalized for marker in ("قرآن", "قران", "آیه", "ايه", "آية", "سوره", "سورة")):
        surah, ayah = _number(numeric.group(1)), _number(numeric.group(2))
        return (surah, ayah) if 1 <= surah <= 114 and 1 <= ayah <= 286 else None
    match = _AYAH_FIRST_RE.search(question)
    if match:
        surah = _surah_number(match.group(2))
        return (surah, _number(match.group(1))) if surah else None
    match = _SURAH_FIRST_RE.search(question)
    if match:
        surah = _surah_number(match.group(1))
        return (surah, _number(match.group(2))) if surah else None
    return None


def parse_hadith_number(question: str) -> int | None:
    match = _HADITH_RE.search(question)
    return _number(match.group(1)) if match else None


def _chunk(row) -> RetrievedChunk:
    from app.retrieval.vector_search import RetrievedChunk as RuntimeRetrievedChunk

    return RuntimeRetrievedChunk(
        chunk_id=row.id,
        source_id=row.source_id,
        chunk_text=row.chunk_text,
        book_title=row.title,
        author=row.author,
        page_number=row.page_number,
        volume=row.volume,
        chapter=row.chapter,
        topic=row.topic,
        verse_key=row.verse_key,
        hadith_number=row.hadith_number,
        category=row.category,
        language=row.language,
        authority_rank=row.authority_rank or 50,
        review_status=row.review_status or "reviewed",
        distance=0.0,
        dense_score=1.0,
        lexical_score=1.0,
        fusion_score=1.0,
        rerank_score=1.0,
    )



def is_exact_request(question: str) -> bool:
    normalized = normalize_query(question)
    return (
        parse_quran_reference(question) is not None
        or (
            parse_hadith_number(question) is not None
            and any(marker in normalized for marker in ("حدیث", "حديث", "hadith"))
        )
    )


def lookup_exact(db: Session, question: str, language: str) -> ExactCitationResult | None:
    from app.database.models import Source, SourceChunk
    quran = parse_quran_reference(question)
    hadith = parse_hadith_number(question)
    normalized = normalize_query(question)

    columns = [
        SourceChunk.id, SourceChunk.source_id, SourceChunk.chunk_text,
        SourceChunk.page_number, SourceChunk.volume, SourceChunk.chapter,
        SourceChunk.topic, SourceChunk.verse_key, SourceChunk.hadith_number,
        Source.title, Source.author, Source.category, Source.language,
        Source.authority_rank, Source.review_status,
    ]

    if quran:
        verse_key = f"{quran[0]}:{quran[1]}"
        row = db.execute(
            select(*columns)
            .join(Source, Source.id == SourceChunk.source_id)
            .where(
                Source.status == "active",
                Source.category == "quran",
                SourceChunk.verse_key == verse_key,
            )
            .order_by(Source.authority_rank.desc())
            .limit(1)
        ).first()
        if not row:
            return None
        chunk = _chunk(row)
        name = _SURAH_NAMES[quran[0] - 1] if 1 <= quran[0] <= 114 else str(quran[0])
        answer = {
            "fa": f"[1] {chunk.book_title} — سوره {name}، آیه {quran[1]}\n{chunk.chunk_text}",
            "ar": f"[1] {chunk.book_title} — سورة {name}، الآية {quran[1]}\n{chunk.chunk_text}",
            "ku": f"[1] {chunk.book_title} — سوورەتی {name}، ئایەتی {quran[1]}\n{chunk.chunk_text}",
            "en": f"[1] {chunk.book_title} — surah {name}, verse {quran[1]}\n{chunk.chunk_text}",
        }[language]
        return ExactCitationResult(answer=answer, chunk=chunk)

    if hadith is not None and ("حدیث" in question or "حديث" in question):
        stmt = (
            select(*columns)
            .join(Source, Source.id == SourceChunk.source_id)
            .where(
                Source.status == "active",
                Source.category == "hadith",
                SourceChunk.hadith_number == str(hadith),
            )
        )
        if any(marker in normalized for marker in ("بخاری", "بخاري", "bukhari")):
            stmt = stmt.where(
                or_(
                    Source.title.ilike("%بخاری%"),
                    Source.title.ilike("%بخاري%"),
                    Source.title.ilike("%bukhari%"),
                )
            )
        prefix_pattern = rf"^[[:space:]]*{hadith}[[:space:]]*[-]"
        row = db.execute(
            stmt.order_by(
                (SourceChunk.chunk_text.op("~")(prefix_pattern)).desc(),
                Source.authority_rank.desc(),
                SourceChunk.id.asc(),
            ).limit(1)
        ).first()
        if not row:
            return None
        chunk = _chunk(row)
        chapter = f"\n{chunk.chapter}" if chunk.chapter else ""
        answer = {
            "fa": f"[1] {chunk.book_title} — حدیث شماره {hadith}{chapter}\n{chunk.chunk_text}",
            "ar": f"[1] {chunk.book_title} — الحديث رقم {hadith}{chapter}\n{chunk.chunk_text}",
            "ku": f"[1] {chunk.book_title} — فەرموودەی ژمارە {hadith}{chapter}\n{chunk.chunk_text}",
            "en": f"[1] {chunk.book_title} — hadith {hadith}{chapter}\n{chunk.chunk_text}",
        }[language]
        return ExactCitationResult(answer=answer, chunk=chunk)

    return None
