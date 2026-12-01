# Rate limiting and Redis

**Decision 026.** Stopping password guessing without slowing real staff down, and without the limit ever switching off.

## What Redis is
A database that keeps everything in memory, so reads and writes take about a millisecond. Each key can have a **timer** after which it deletes itself. That makes it ideal for short-lived things: counters, a cache, a job list. It is not for anything that must never be lost; that's Postgres.

Locally it runs in Docker next to Postgres (`infra/docker-compose.yml`, container `aliquot-redis-1`, about 7 MB of memory). Python talks to it with **redis-py** (`uv add redis` · pip: `pip install redis`).

| Postgres | Redis |
| --- | --- |
| On disk, permanent | In memory, can be lost |
| Patients, results, staff, audit | Counters, cache, Celery's job list |
| Rich queries (SQL) | Simple commands: `INCR`, `GET`, `EXPIRE`, `DEL` |

**Celery isn't Redis.** Celery is a worker program that does slow jobs (PDFs, WhatsApp). Redis is the job list it reads from. Celery comes later. Rate limits use Redis on their own.

## What rate limiting is
Counting attempts and refusing once there are too many. Ours, per lab:
- **5 wrong passwords for one email from one IP** in 10 minutes: stops guessing one person's password.
- **20 wrong passwords from one IP** across emails: stops trying one common password on many accounts ("password spraying").

At the limit, even the right password is refused until the window ends. Otherwise a guesser would learn the moment they got it right.

**How long does someone wait?** At most 10 minutes, counted from their **first** wrong try (the timer starts then and isn't pushed back). Five wrong tries in 3 minutes means about 7 more minutes. Retrying while blocked doesn't add time, because blocked attempts aren't counted. Then the count is back to zero, with 5 fresh tries. A right password also resets it. When the database is counting (Redis down), it looks back over the last 10 minutes, so tries come back one by one as old failures age out. Either way, nobody waits longer than 10 minutes.

## How a counter that forgets works
```
INCR signin:tavnit:<hash of email>:<ip>       → 1, 2, 3…
EXPIRE signin:tavnit:…  600  NX               → delete in 10 min (NX: only set on the first try)
```
Where: `app/core/rate_limit.py` (`counts`, `hit`, `clear`) and `_limit_keys` / `_over_limit_in_redis` in `app/modules/auth/service.py`.

**Order matters.** The Redis check runs before the database is opened and before the slow Argon2 password check. A blocked attacker costs us a 1 ms Redis call, nothing more.

## When Redis is down
The audit log already records every failed sign-in, with the email and IP. So the backup counts those rows for the last 10 minutes (`_over_limit_in_database` → `audit.count_since`). A partial index keeps that about 0.2 ms: it holds only failed sign-ins, ordered by lab, IP and time.

Two details:
- **Short timeout plus a pause.** We wait at most 0.3 s for Redis. After a failure we don't try it again for 30 s, so a dead Redis doesn't slow every sign-in.
- **`ip = …`, not `IS NOT DISTINCT FROM`.** Both mean "equal, treating NULL as a value", but only `=` / `IS NULL` let Postgres use the index on `ip`. EXPLAIN ANALYZE showed the difference.

## Whose IP is it?
Requests go browser → Vercel → Render → API. The API's direct connection is Render's proxy, the same for everyone.
- **Vercel** knows the real visitor IP and puts it in `x-real-ip`, replacing anything the browser sent.
- **Our proxy** (`apps/web/src/proxy.ts`, Next.js runs it before the `/api/v1` rewrite) copies that IP into `x-aliquot-client-ip` and adds `x-aliquot-proxy-secret`.
- **The API** (`client_ip` in `app/modules/auth/dependencies.py`) believes the IP only if the secret matches. Anyone can call the API directly with made-up headers. Without the secret, they all share the direct connection's single, strictly limited group.

The secret is compared with `hmac.compare_digest`. A normal `==` stops at the first wrong character, so response times could leak how much of a guess was right.

## Tests
- `apps/api/app/modules/auth/tests/test_rate_limit.py`: each limit with Redis and with the database; blocked attempts write nothing when Redis is up; keys expire and hide emails; a right password resets the count; Redis down still blocks; the 15-minute window; forged IP headers ignored.
- `apps/web/src/lib/api/forward-headers.test.ts`: the proxy replaces forged headers and forwards nothing without a secret.
- CI's API job runs Redis as a service next to Postgres (`.github/workflows/ci.yml`).
