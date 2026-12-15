# 062: Security headers on every response, and security scanners in CI

**Date:** 2026-12-15 · **Status:** Accepted

## Context
Stage 16 starts with TESTING.md §11. A check of what already runs found:
- Ruff's Bandit rules and the targeted tests run on every PR.
- **Neither the website nor the API sent any security headers** (no Content-Security-Policy, HSTS, framing protection, referrer policy).
- There was no secret scanning, no dependency audit and no code scanning in CI.

## Decision
- **Website** (`next.config.ts`, built by `lib/security/headers.ts`), on every page:
  - **Content-Security-Policy:**
    - scripts and styles from our own origin;
    - images from us, `data:` (2FA QR codes) and `blob:` (report previews);
    - frames only from `blob:` (PDF previews);
    - connections to us and to the API's origin (live updates go straight to the API, decision 036);
    - no plugins (`object-src 'none'`), `base-uri` and `form-action` ourselves;
    - **nothing may frame Aliquot** (`frame-ancestors 'none'`), which stops click-jacking.
    - `'unsafe-inline'` remains for scripts and styles because Next.js puts small inline scripts in prerendered pages. A per-request nonce would force every page to render on demand and lose the prerendering (decision 018). React escaping and the other directives still apply. Revisit if Next.js supports nonces with prerendering.
    - `next dev` also gets `'unsafe-eval'` and WebSockets for hot reload; production never does.
  - **HSTS** (two years), **nosniff**, **X-Frame-Options: DENY**, **Referrer-Policy: strict-origin-when-cross-origin**, and the patient result page `/r` sends **no referrer** at all. **Permissions-Policy** turns off camera, microphone, location, payment and USB.
- **API** (`core/security_headers.py`), on every response:
  - `default-src 'none'; frame-ancestors 'none'`, nosniff, DENY, `no-referrer`;
  - **`Cache-Control: no-store`** unless the endpoint sets its own rule (public logos do), because responses carry patient data;
  - **HSTS** on staging and production.
  - It's a plain ASGI middleware, so streamed live updates pass through untouched.
- **`security.yml`** on every PR, every push to main and nightly:
  - **gitleaks:** the whole history scanned for leaked secrets; the binary's checksum is verified before use;
  - **pip-audit** and **pnpm audit:** known vulnerabilities in what the API and the web ship (the web fails on high or critical);
  - **CodeQL**, security-extended queries for Python and TypeScript, with results in GitHub's Security tab;
  - **Semgrep** with OWASP, Python, TypeScript and React rules, failing on ERROR findings (tests excluded).
- **Dependabot** opens weekly PRs for outdated or vulnerable packages and actions. Each runs the full CI.

## Alternatives considered
- **A nonce-based strict CSP now.** It costs every page its prerender; not worth it while React escaping and the rest of the policy already guard the screens.
- **Scanning only at release.** Vulnerabilities are published daily, so the nightly run catches them even when our code doesn't change.

## Consequences
- Both dependency audits were clean when this was written.
- The first gitleaks run may flag test-only values (e.g. the e2e authenticator secret); those get an allowlist entry naming the file, never a blanket rule.
- Tests: `lib/security/headers.test.ts`, `health/tests/test_security_headers.py`; the full e2e suite runs with the policy on.
