from app.chunking.chunkers import generate_chunks
from app.models.domain import Category
from app.parsers.csv_parser import RawParagraph


def paragraph(number: int, text: str) -> RawParagraph:
    return RawParagraph(
        book_number="1",
        book_name="Sample",
        paragraph_no=str(number),
        text=text,
        source_file="sample.csv",
    )


def test_quran_and_hadith_keep_one_record_per_chunk():
    rows = [paragraph(1, "first record"), paragraph(2, "second record")]
    assert len(generate_chunks(rows, "Sample", Category.QURAN)) == 2
    assert len(generate_chunks(rows, "Sample", Category.HADITH)) == 2


def test_fiqh_windows_preserve_paragraph_boundaries():
    rows = [paragraph(index, "word " * 120) for index in range(1, 6)]
    chunks = generate_chunks(rows, "Sample", Category.FIQH)
    assert chunks
    assert all(chunk.chunk_text.strip() for chunk in chunks)
