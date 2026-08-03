# Data directory

The real Quran and Sahih al-Bukhari corpora used in the author's local evaluation are **not included** in this public repository. The verified local database contained 18,712 chunks and 18,712 embeddings at the time of the v7.1.1 portfolio snapshot.

## Expected raw CSV schema

`Book_Number, Book_name, Paragraph_No, Text`

The parser also accepts several lowercase aliases documented in `backend/app/parsers/csv_parser.py`.

## Whitelist

Copy `data/whitelist/books_metadata.sample.csv` to `data/whitelist/books_metadata.csv`, edit the metadata, and place matching CSV files in `data/raw_csv/`. Every source must have a known license or documented permission before ingestion. Do not commit full corpora, generated embeddings, database dumps, or private research notes.
