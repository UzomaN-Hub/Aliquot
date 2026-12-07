# 044: The audit log screen

**Date:** 2026-12-07 · **Status:** Accepted

## Context
PAGES 34 lists an audit log; ROLES.md says the Manager views all of it, Chief Scientists their assigned sections, nobody else. Every module has been writing `audit_log` entries since Stage 3 (append-only, same transaction as the change), but nobody could read them without database access. Uzoma asked early on where "the reasons for everything" are kept. This screen is the answer. It's part of Stage 10 and needs no messaging provider, so it was built while WhatsApp and Termii wait.

## Decision
- **API:** `GET /v1/audit`, newest first, 50 entries a page.
  - Filters: area, from/to day (in the lab's timezone), person, sample barcode.
  - The filters are query parameters, and none of them is patient data: an area name, dates, a staff id, a lab barcode.
- **Areas:**
  - Results and reports (`result.`, `report.`, `result_link.`)
  - Samples (`sample.`)
  - Front desk (`patient.`, `request.`, `doctor.`)
  - Staff and sign-in (`staff.`, `auth.`)
  - Catalogue (`catalogue.`)
- **Plain words.** Each action code has a label ("Verified and released results", "Wrong phone digits on a result link"). Unknown codes fall back to a readable form of the code.
  - "Who" is the staff member's name, or "System", "Patient (by link)", "Platform support". Anyone whose name can't be found shows as "A former staff member".
  - The item is the sample's barcode or the staff member's name.
- **Keyset paging.** Each page continues after the last row shown (`at`, `id`), with no OFFSET, so page 500 is as fast as page 1. Migration 0020 adds `audit_log_lab_at_idx (lab_id, at DESC, id DESC)` on the partitioned table, so every monthly partition has it.
- **Chief Scientists** see sample entries only, and only for samples of their own sections.
  - Which section a sample belongs to is the samples module's knowledge, so the audit module asks the samples service (no cross-module SQL). It reads in batches of 200 and filters until a page fills, up to 10 batches per request.
  - Chief Scientists don't see `before` values or IP addresses. The Manager does.
- **Details** (the recorded before/after) open per row. Nothing on the screen can change anything; the database has no UPDATE or DELETE grant on `audit_log` anyway.
- **Menu:** "Audit log" for Managers and Chief Scientists.

## Alternatives considered
- **OFFSET paging:** simple, but slows down linearly with depth and skips or repeats rows when new entries arrive while reading.
- **Store the section on every audit row:** faster filtering for Chief Scientists, but most actions have no section, and old rows would need backfilling. Can be revisited if Chief Scientists' pages get slow on very large labs.
- **Full-text search across details:** details may hold patient names, and searching them would put names in URLs. Filtering by barcode covers "what happened to this sample".

## Consequences
- The lab statement (Stage 15) and the daily report can reuse the same areas and labels.
- New actions should get a plain-words label in `ACTION_LABELS` when they're added.
