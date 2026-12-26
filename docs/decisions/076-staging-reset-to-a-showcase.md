# 076: Reset staging to a clean showcase

**Date:** 2026-12-26 · **Status:** Accepted

## Context
Staging collected months of test subjects: e2e labs, performance labs, Tavnit runs, demo top-ups. As a portfolio showcase (decision 066) it should look fresh: the console, plus one fictional demo lab to show clients and interviewers.

## Decision
- **`app/scripts/staging_reset.py`**:
  - copies the console's super-admins aside (`platform_admins`, `platform_recovery_codes`: passwords, encrypted authenticator secrets, recovery codes);
  - migrates the database down to nothing and back up, rebuilding every table, function and policy;
  - puts the admins back unchanged.

  It refuses anything but staging and does nothing without `--confirm RESET`.
- **`reset-staging.yml`** runs it by hand from the Actions tab, with RESET typed in. It then creates the demo lab (Stark Labs by default) through the existing demo seed.
- **Database roles survive:** the foundation migration leaves roles in place when going down, so the API's connection passwords are untouched.
- **Stored files** (report PDFs, logos) live in the storage bucket and are emptied there by hand.

## Alternatives considered
- **Delete labs row by row.** That means ordered deletes across 40 tables, against an append-only audit design, and is easy to get wrong. Rebuilding from the migrations is what CI already proves on every PR (down, then up).
- **A new Supabase project.** It would need new keys everywhere (Render, Vercel, GitHub secrets).

## Consequences
- Irreversible by design; the typed confirmation is the guard.
- Proven on a throwaway local database: the wrong confirmation does nothing; RESET leaves 0 labs and the admin intact.

## Correction (26 Dec 2026): empty the tables, don't migrate down
The first run on staging failed at the downgrade 0023 → 0022: it re-adds a check (`parameters_formula_check`) that existing rows break. CI proves the down path only on an empty database. Alembic ran the whole downgrade in one transaction, so staging rolled back untouched (confirmed: the next deploy found nothing to migrate and its smoke test passed).

The reset now **empties every table** except `platform_admins`, `platform_recovery_codes` and `alembic_version`, with one `TRUNCATE … RESTART IDENTITY CASCADE` in one transaction. It checks the admin count is unchanged before committing. The structure, functions, policies and grants are untouched. Proven on a throwaway database with real data (test labs, console admins, 2,000 samples): 53 tables emptied, every admin kept, 0 labs left; the demo seed then created Stark Labs.
