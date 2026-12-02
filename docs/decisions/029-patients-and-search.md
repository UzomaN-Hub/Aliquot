# 029 — Patients: forgiving search, duplicate warning, estimated birth dates

**Date:** 2026-12-02 · **Status:** Accepted

## Context
Stage 5 starts at the front desk: find the patient or register them (FLOWS §3). In practice:
- names are typed with spelling variations ("Eze", "Ezeh"), in any order, by busy staff;
- phones arrive as "0803 123 4567", "+234 803…" or "2348031234567";
- many patients know their age but not their birth date;
- duplicates are the classic lab-system mess: two records for one person splits their history.

Reference ranges depend on sex and age, so both are always needed.

## Decision
- **`patients` table** (migration 0009): lab-owned, RLS forced, no DELETE (merging comes later via `merged_into_id`).
  - Sex and date of birth are required. `dob_estimated` marks a birth date worked out from an age.
- **Search:**
  - **Names:** `pg_trgm` trigram GIN index on a generated `search_name` (lower-cased "surname other names"). Matching uses word similarity (typos, other order) plus a plain substring (exact fragments). Best match first.
  - **Phones:** stored in one form (digits with country code; Nigerian `0…` → `234…`), found by B-tree "starts with".
  - **Hospital numbers:** exact or "starts with", any case.
  - A query with digits tries numbers; one with letters tries names; "TVN-0002" tries both, numbers first.
- **Never in a URL:** search is `POST /v1/patients/search` with the query in the body. Names and phones are patient data and would otherwise land in browser history and access logs (CLAUDE.md).
- **Duplicate warning:** same full name and birth date, or same phone.
  - Registering returns `409 possible_duplicate`, and `POST /v1/patients/duplicates` lists the matches.
  - Front desk either picks the existing patient or registers with `confirm_new`; that choice is recorded in the audit entry.
- **Ages:** "30 years", "6 months" or "10 days" become an estimated birth date in the **lab's** timezone, with month ends handled (29 Feb, 31 Mar → 28 Feb). We wrote this ourselves rather than add a date library.
- **Who:** only Front Desk registers or edits (ROLES.md), but everyone signed in can search, because scientists need patients for results.
- **Audit:** registration, plus every correction with before and after values. A changed sex or birth date changes which reference range applies, so the old value matters. The audit log is clinical-grade storage; plain application logs never get patient data.

## Alternatives considered
- **GET search with `?q=`:** simplest, but leaks names into logs and history.
- **`LIKE '%…%'` only:** misses typos and still needs the trigram index to avoid a full scan.
- **Block duplicates outright:** two different people can share a name and birthday; front desk must be able to say so.
- **Birth date optional:** would leave results without a usable reference range.

## Consequences
- EXPLAIN ANALYZE, 200k patients with varied names: name search 20–29 ms (trigram bitmap index scans), phone search 0.06 ms.
  - Worst case: tens of thousands of near-identical names make Postgres scan instead (about 300 ms). We'll revisit with real data in Stage 16.
- Supabase may keep `pg_trgm` in its `extensions` schema. The migration asks for `public`; the staging deploy confirms it.
