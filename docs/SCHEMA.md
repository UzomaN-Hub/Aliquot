# Aliquot — Database Schema

**Status:** Agreed · 18 Nov 2026 · PostgreSQL 15+ on Supabase

## Global rules
| Rule | Detail | Why |
| --- | --- | --- |
| Primary keys | **UUIDv7** | Time-ordered, so new rows append to the end of the B-tree index (fast inserts, no fragmentation like random UUIDv4); still unguessable in URLs |
| Tenant column | Every lab-owned table has `lab_id NOT NULL` | RLS and tenant scoping |
| Tenant-safe foreign keys | Composite FKs `(lab_id, x_id)` → `(lab_id, id)` | The database itself refuses a row in lab A pointing at lab B's data |
| RLS | `ENABLE` + `FORCE ROW LEVEL SECURITY`, policy `lab_id = current_setting('app.current_lab_id')::uuid` | Second lock behind the API |
| Timestamps | `created_at`, `updated_at` (timestamptz, UTC) | |
| Who did it | `created_by`, `updated_by` → `users` | |
| Deletes | No hard deletes of clinical data; `archived_at` where needed | Medico-legal |
| Money | `bigint` kobo | No float rounding |
| Snapshots | Prices, units and reference ranges are copied onto requests/results at the time of use | Editing the catalogue never changes history |
| Enums | Postgres enums for fixed sets (status, flag, sex, priority, section) | Integrity + small storage |

## Module map
```
tenants ─ staff/auth ─ catalogue ─ patients ─ requests ─ samples ─ results ─ verification
                                                                     │
                                              alerts ─ delivery ─ audit ─ reports
```

---

## 1. Platform & tenants
- **labs** — id, name, slug (subdomain, unique), legal_name, address, phone, email, logo_key, timezone, status (`active`/`suspended`/`closed`; decision 034), settings (jsonb: escalation minutes, link expiry days, pay-later allowed), suspended_at, closed_at *(set exactly when closed; slug never reused)*
- **lab_sections** — lab_id, section (`chem_path`/`haematology`/`microbiology`), enabled
- **platform_admins** — id, email, password_hash, totp_secret_enc, last_login_at *(no lab_id; no grants on clinical tables)*

## 2. Staff & auth
- **users** — id, lab_id, full_name, email (unique per lab), phone, password_hash, status (`invited`/`active`/`deactivated`), totp_secret_enc, totp_required, totp_last_step, totp_failed_attempts, totp_locked_until, last_login_at
- **user_roles** — lab_id, user_id, role (`manager`/`chief_scientist`/`lab_scientist`/`front_desk`)
- **user_sections** — lab_id, user_id, section
- **idempotency_keys** — lab_id, user_id, key, request_hash, response_status, response_body (jsonb), created_at *(PK lab_id + user_id + key; one finished write per key; decision 027)*
- **recovery_codes** — id, lab_id, user_id, code_hash (SHA-256, unique), created_at, used_at, revoked_at *(single use; partial index on usable codes; decision 024)*
- **sessions** — id, user_id, family_id, refresh_token_hash, user_agent, ip, expires_at, revoked_at, replaced_by *(reuse of a revoked token → revoke whole family)*
- **auth_tokens** — id, user_id, purpose (`invite`/`reset`), token_hash, expires_at, used_at

## 3. Catalogue (lab's own copy, seeded from Aliquot defaults)
- **specimen_types** — id, lab_id, code (SERUM), name (Serum, Whole blood, Urine, Swab…), container (Plain, EDTA, Fluoride, Citrate, Heparin, Sterile container)
- **tests** — id, lab_id, section *(FK to lab_sections)*, code (EUCR), name, specimen_type_id, price_kobo *(null until set)*, tat_minutes, active, sort, updated_by *(never deleted; switched off)*
- **panel_items** — lab_id, panel_test_id, child_test_id, sort *(deferred until a test needs it; decision 028)*
- **parameters** — id, lab_id, test_id, code (K), name, unit, decimals, value_type (`numeric`/`text`/`choice`), choices (jsonb), formula (`anion_gap`/`egfr_ckd_epi_2021`/`ldl_friedewald` only), sort
- **reference_ranges** — id, lab_id, parameter_id, sex (`M`/`F`/`any`), age_min_days, age_max_days, low, high, critical_low, critical_high, created_by, retired_at, retired_by *(retired, never deleted; checks: low ≤ high, criticals outside normal; decision 028)*
- **organisms** — id, lab_id, name *(unique per lab, ignoring case)*, gram (`pos`/`neg`/`n/a`), active *(retired, never deleted; decision 056)*
- **antibiotics** — id, lab_id, name *(unique per lab, ignoring case)*, class, active
- **antibiotic_panels** — id, lab_id, name (e.g. Urine, Gram-negative), active; **antibiotic_panel_items** — lab_id, panel_id, antibiotic_id, sort *(bench order; replaced on edit)*
- **rejection_reasons** — lab_id, label

## 4. Patients & doctors
- **patients** — id, lab_id, hospital_no (unique per lab when set), surname, other_names, sex (`M`/`F`), date_of_birth, dob_estimated, phone *(digits with country code)*, email, address, search_name *(generated, trigram-indexed)*, merged_into_id, created_by, updated_by *(decision 029; consent_at arrives with delivery)*
- **doctors** — id, lab_id, name, phone *(digits; same phone = same doctor)*, facility, ward_or_clinic, search_name *(trigram)*, created_by

*A person seen at two labs is two separate patients. Labs never share patient records.*

## 5. Requests & samples
- **requests** — id, lab_id, lab_no (unique per lab, `YYMMDD-NNNN`, e.g. `261202-0042`), patient_id, doctor_id *(null: self-referred)*, priority (`routine`/`stat`), clinical_details, amount_kobo, payment_status (`awaiting`/`paid`/`pay_later`), payment_method (`cash`/`transfer`/`pos`), paid_at, paid_by, pay_later_reason, created_by *(decision 031)*
- **lab_no_counters** — lab_id, day, last *(one row per lab per day, bumped atomically)*
- **request_items** — lab_id, request_id, test_id, section, price_kobo, test_code, test_name *(all copied when requested)*
- **sample_tests** — lab_id, sample_id, test_id, test_code *(which tests are in which container; decision 033)*
- **samples** — id, lab_id, request_id, barcode (unique per lab, `<lab no.>-<CP|HM|MB><n>`), specimen_type_id, specimen_name, container *(copied)*, section, status (`awaiting_collection`/`collected`/`received`/`rejected`/`in_progress`/`resulted`/`released`), collected_at/by, received_at/by, rejected_at/by, rejection_reason, due_at, recollection_of_id, is_stat *(copied from the request; decision 036, partial index `samples_worklist_idx` in worklist order)* *(partial indexes for Front Desk's Home, decision 053: `samples_awaiting_collection_idx`; `requests_awaiting_payment_idx` on requests; decision 054: `sample_events_status_at_idx` on sample_events (lab, status, time), `requests_paid_at_idx`)* *(decision 035: CHECKs keep who + when together; a rejected sample has who, when and a reason from: haemolysed, clotted, insufficient, wrong_container, unlabelled, other)*
- **sample_events** — lab_id, sample_id, from_status, to_status, at, by, note *(status history; powers the timeline and TAT)*

## 6. Results (chemical pathology & haematology)
- **test_runs** — id, lab_id, sample_id, test_id, status (`pending`/`entered`/`verified`/`released`/`amended`), current_version, entered_at/by *(one per test per sample; decision 037)*, verified_at/by, released_at *(decision 038: release after verification, checked by the database)* *(decision 039: `amended` once a released result is amended; the sample stays released)*
- **results** — id, lab_id, test_run_id, parameter_id, version, parameter_code/name *(snap)*, value_numeric, value_text, unit *(snap)*, ref_low/ref_high/crit_low/crit_high *(snap)*, range_note *(why no flag)*, flag (`N`/`H`/`L`/`CH`/`CL`/`ABN`, null when no range applies), is_calculated, is_current, entered_by, entered_at, amend_reason *(decision 037: the app role may UPDATE only `is_current`; values are never edited)*
- **result_comments** — lab_id, test_run_id, kind (`blood_film`/`general`), structured (jsonb), text, version

## 7. Microbiology
- **micro_reports** — id, lab_id, sample_id, test_id *(one per test per sample)*, stage (`microscopy`/`culture`/`identification`/`sensitivity`), status (`in_progress`/`preliminary`/`final`/`amended`), current_version, created_at, updated_at *(decision 057)*
- **micro_versions** — id, lab_id, report_id, version, stage, work *(jsonb: the whole worksheet — macroscopy, microscopy, Gram stain, culture, comment; isolates and S/I/R from Stage 13)*, entered_by, entered_at, reason *(INSERT and SELECT only: never changed; decision 057)*
- **Isolates and susceptibilities** live inside `micro_versions.work` (decision 058), so they're versioned with the rest of the worksheet: isolates[] (organism_id, organism and gram *(copied from the lab's list by the server)*, growth (`scanty`/`light`/`moderate`/`heavy`), colony_count, panel, susceptibilities[] (antibiotic_id, antibiotic *(copied)*, result (`S`/`I`/`R` or not read), zone_mm, mic))

## 8. Verification
- **verifications** — id, lab_id, sample_id, test_run_id or micro_report_id, kind (`preliminary`/`final`/`amendment`), verified_by, verified_at, comment, reason

## 8b. Lab statements
- **statements** — id, lab_id, kind (`summary`/`detailed`), period_from, period_to *(at most a year)*, sections (lab_section[]), status (`pending`/`ready`/`failed`), data *(jsonb: counts per section; detailed adds one line per sample)*, pdf_key, pdf_sha256, requested_by, requested_at, ready_at *(decision 060; only the worker's columns can be updated)*

## 9. Alerts
- **critical_alerts** — id, lab_id, sample_id, result_id *(unique: one alert per result version)*, section, parameter_code, doctor_id, status (`open`/`acknowledged`/`withdrawn`), level (1 doctor, 2 chief scientist, 3 manager), raised_at, next_escalation_at, acknowledged_at, acknowledged_by, acknowledged_how, closed_at. Escalation sweep reads due alerts only through `critical_alerts_due` (decision 045)
- **alert_deliveries** — lab_id, alert_id, level, channel (`whatsapp`/`sms`/`in_app`), recipient, status, provider_message_id, sent_at, error

## 10. Delivery
- **result_links** — id, lab_id, sample_id, audience (`patient`/`doctor`), token_hash *(SHA-256; the token itself is never stored)*, expires_at, failed_attempts, locked_until, first_opened_at, last_opened_at, revoked_at *(replaced by a newer link, or stopped after 10 wrong tries)*, created_by, created_at. The public page finds a link's lab only through `result_link_lab` (decision 043)
- **reports_pdf** — lab_id, sample_id, version *(1 on release, +1 per amendment; earlier versions kept)*, kind (`preliminary`/`final`/`amended`), storage_key, sha256 *(checked on every opening)*, size_bytes, source_event_id *(unique: one report per outbox event)*, generated_at. SELECT and INSERT only for the app (decision 041)
- **outbox** — id, lab_id, event_type, payload (jsonb, ids only), created_at, available_at *(next pickup: lease or backoff)*, attempts, processed_at, failed_at, last_error *(class name, or our own safe message; never patient data)*. No UPDATE of what an event says and no DELETE for the app; workers find due events across labs only through `outbox_claim_due` (decision 040)
- **messages** — lab_id, channel, recipient, template, status, provider_id, cost_kobo, sent_at

## 11. Audit
- **audit_log** — id, lab_id, actor_type (`user`/`platform_admin`/`system`/`doctor_link`), actor_id, action, entity, entity_id, before (jsonb), after (jsonb), ip, at
*Partitioned by month. Insert-only: no UPDATE/DELETE grants.*

---

## Key indexes
| Table | Index | Serves |
| --- | --- | --- |
| samples | unique `(lab_id, barcode)` | Scan barcode at reception |
| requests | unique `(lab_id, lab_no)` | Lab no. search |
| samples | `(lab_id, section, status, priority, due_at)` | Worklist, already sorted STAT → due |
| test_runs | `(lab_id, status)` partial `WHERE status = 'entered'` | Verification queue |
| patients | GIN trigram on `surname \|\| ' ' \|\| other_names` | Fuzzy name search |
| patients | `(lab_id, phone)`, unique `(lab_id, hospital_no)` | Front desk lookup |
| results | `(test_run_id, parameter_id) WHERE is_current` | Current values |
| results | `(lab_id, patient via test_run, parameter_id, entered_at)` | Previous results / trends |
| critical_alerts | `(next_escalation_at) WHERE status = 'open'` | Escalation sweep |
| critical_alerts | `(lab_id, section, raised_at) WHERE status = 'open'` | Alerts page and banner |
| outbox | `(available_at) WHERE processed_at IS NULL AND failed_at IS NULL` | Worker pickup |
| result_links | unique `(token_hash)` | Public link open |
| audit_log | `(lab_id, entity, entity_id, at)` per partition | One sample's history |
| audit_log | `(lab_id, at DESC, id DESC)` per partition | Audit screen, newest first, keyset pages (decision 044) |

## Core relationships
```mermaid
erDiagram
  labs ||--o{ users : employs
  labs ||--o{ patients : registers
  patients ||--o{ requests : has
  doctors ||--o{ requests : orders
  requests ||--o{ request_items : contains
  requests ||--o{ samples : produces
  samples ||--o{ sample_events : logs
  samples ||--o{ test_runs : "tested by"
  test_runs ||--o{ results : "versioned values"
  samples ||--o{ micro_reports : "micro work"
  micro_reports ||--o{ micro_isolates : grows
  micro_isolates ||--o{ micro_susceptibilities : tested
  results ||--o| critical_alerts : triggers
  critical_alerts ||--o{ alert_deliveries : sends
  samples ||--o{ result_links : shared
```
