from app.retrieval.text_normalization import normalize_query


def test_arabic_persian_letter_normalization():
    normalized = normalize_query("كِتاب يكى")
    assert "کتاب" in normalized
    assert "یکی" in normalized
