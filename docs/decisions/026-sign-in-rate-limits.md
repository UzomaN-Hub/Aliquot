# 026 — Sign-in rate limits: Redis first, the database as backup

**Date:** 2026-12-01 · **Status:** Accepted

## Context
ARCHITECTURE.md §9 asked for "5 sign-in attempts per 15 minutes per email + IP" (now 10, see below). Without a limit, a scammer can try passwords forever. Two problems came up:
1. **Where to count.** STACK.md plans Redis for this, but staging has no Redis yet, and Uzoma asked that the limit never switch off just because Redis is down.
2. **Whose IP.** Requests go browser → Vercel → Render → API. The API's direct connection is Render's proxy, the same for every visitor, so a per-IP limit would treat everyone as one person. Trusting the `X-Forwarded-For` header isn't safe either: anyone can call `aliquot-api.onrender.com` directly and put any IP in it.

## Decision
- **Limits (per lab):** 5 wrong passwords for one email from one IP, and 20 from one IP across all emails, which catches one password tried on many accounts. Both cover **10 minutes** (Uzoma: 15 felt too long), counted from the first wrong try, so nobody waits longer than 10 minutes, and blocked retries don't add time. At the limit, sign-in answers `429 too_many_sign_in_attempts` ("Wait up to 10 minutes…") even for the right password. A right password resets that email's count. The 2FA code lock (decision 024) is separate and stays in Postgres.
- **Redis first.** The counts are checked in Redis **before the database is touched** and before the slow password hash. A flood of blocked attempts costs the database nothing. Counters expire on their own (`INCR` + `EXPIRE NX`). Emails are hashed inside keys.
- **The database as automatic backup.** If Redis isn't configured or doesn't answer within 0.3 s, the API counts the `auth.sign_in_failed` entries the audit log already holds, for that lab, IP, email and the last 10 minutes. A partial index (`audit_log_sign_in_failed_idx`, migration 0006) makes this about 0.2 ms. After a Redis failure, Redis is skipped for 30 s so sign-in isn't slowed by repeated timeouts, and a warning is logged without emails or IPs. The audit log is always written, so the backup count is exact, not a fresh start.
- **The visitor IP comes from our own proxy.** `apps/web/src/proxy.ts` takes the IP Vercel sets (`x-real-ip`, which Vercel overwrites so a browser can't fake it) and forwards it with a shared `PROXY_SECRET`. The API believes the forwarded IP only when the secret matches (constant-time compare). Otherwise it uses the direct connection, which puts direct callers into one strictly limited group. Without a secret (local, CI), the direct connection is used.
- **Library:** `redis` (redis-py, the official client) used directly, in `app/core/rate_limit.py`. SlowAPI (STACK.md) limits whole requests by a key taken from the URL or headers. It can't key on the email in the body, can't count only *failed* attempts, and has no database backup, so it doesn't fit this job. It stays in STACK.md for plain per-route limits later, e.g. public patient links (Stage 9).

## Alternatives considered
- **If Redis is down, allow everything:** the gap scammers wait for. Uzoma rejected it.
- **If Redis is down, refuse every sign-in:** locks whole labs out over a counter.
- **Database only:** works, but every blocked attempt costs a database round trip, and Redis is needed anyway for Celery, cache and live updates.
- **Trust `X-Forwarded-For` (rightmost N hops):** spoofable through the public Render address, and fragile if Vercel or Render change how many hops they add.

## Consequences
- New settings: `REDIS_URL` (API, optional) and `PROXY_SECRET` (API and web, the same value; deployed environments only).
- Staging needs a Redis (Render Key Value, free) and the secret on both Render and Vercel. Until then the database count applies, and all staging visitors share one IP group.
- CI's API job runs a Redis service; tests cover Redis, Redis down, the 10-minute window, and forged IP headers.
- Email lockout notices wait for email (outbox + Resend).
