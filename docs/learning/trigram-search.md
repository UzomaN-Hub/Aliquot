# Trigram search: finding "Adeyemi" when someone types "adeyemmi"

**Decision 029.** Used by patient search (`apps/api/app/modules/patients/repository.py`).

## What a trigram is
Every group of three letters in a word, with padding at the edges:
```
"eze"  →  "  e", " ez", "eze", "ze "
```
Two spellings that share most of their trigrams are probably the same name. "adeyemi" and "adeyemmi" share almost all of theirs, so they score as very similar even though `=` and `LIKE` would say "no match".

Postgres does this with the **`pg_trgm`** extension:
- `similarity(a, b)`: 0 (nothing shared) to 1 (identical).
- `word_similarity(a, b)`: how well `a` matches some part of `b`. Good for "ifeoma" inside "adeyemi ifeoma".
- `b %> a`: true when `word_similarity(a, b)` passes the threshold (0.6 by default). This is the form the index can speed up.

## Why an index matters
Without one, every search reads every patient: fine for 100, slow for 200,000. A **GIN index** (Generalized Inverted iNdex) works like the index at the back of a book. For each trigram it lists which rows contain it. A search looks up the query's trigrams and only checks the rows they point to.
```sql
CREATE INDEX patients_search_name_trgm_idx ON patients USING gin (search_name gin_trgm_ops);
```
`search_name` is a **generated column**: the database itself keeps `lower(surname || ' ' || other_names)` up to date, so case and name order don't matter and no code can forget to update it.

## What EXPLAIN ANALYZE showed us
- With 200k varied names: `Bitmap Index Scan on patients_search_name_trgm_idx`, 20–29 ms.
- With 200k copies of ten surnames, almost every row looked like "adeyemi". Postgres correctly chose to read the whole table (300 ms), because the index would point at most rows anyway. Test data must look like real data, or EXPLAIN tells you about the wrong world.

## Not in the URL
Search is `POST /v1/patients/search` with the name in the body. A `GET ?q=Adeyemi` would write patient names into browser history and every proxy and server log on the way (CLAUDE.md: no patient data in URLs or logs).

## Tests
`apps/api/app/modules/patients/tests/test_patients_api.py`: typos, other name order, partial names, phones as typed, hospital numbers, best match first, other labs never found.
