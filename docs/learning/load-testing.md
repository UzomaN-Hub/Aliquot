# Load testing with k6

**What it is.** k6 is a load-testing tool: you write a script (in JavaScript) describing what one user does, and k6 runs hundreds or thousands of copies at once, called **virtual users (VUs)**. It measures every request and checks the numbers against your **thresholds**.

**Why we use it.** Query checks (decision 064) prove each query is fast alone. Load tests prove the whole system stays fast when 200 staff work at the same time, and tell us what happens beyond that.

**What goes wrong without it:** everything feels instant with one tester, then the lab's busiest morning finds the limit for us, with patients waiting.

**Words you'll see**
- **p95:** 95% of requests were faster than this. Averages hide the slow ones; p95 doesn't.
- **Threshold:** a pass mark, e.g. `p(95)<200` or `rate<0.001` failures.
- **Stages / ramping:** how the number of VUs changes over time.
- **Load / stress / spike / soak:**
  - **load:** a normal busy day;
  - **stress:** keep adding users until it breaks;
  - **spike:** a sudden jump;
  - **soak:** hours of normal load, to catch slow leaks.
- **Arrival rate:** "167 sign-ins every second", however long each takes (the login storm).

**How we sign 200 staff in.** `load_sessions.py` creates real sessions in the test database and gives k6 their refresh tokens. Each VU swaps its token through the real `/refresh` endpoint, exactly as the browser does every 15 minutes. Because tokens rotate, each VU needs its own session (`--copies`).

**Try it yourself** (Docker running, API on port 8001; on Windows start it with `--reload`, see decision 065):
```
docker run --rm -v "${PWD}/load:/scripts:ro" -v "<folder with sessions.json>:/data" -e API_URL=http://host.docker.internal:8001 grafana/k6:2.4.0 run -e SESSIONS=/data/sessions.json -e PROFILE=smoke /scripts/day.js
```
Long runs belong on CI: GitHub → Actions → Load tests → Run workflow → choose a profile.

**Where it's used in Aliquot**
- `apps/api/load/lib.js`: sessions, refresh, the summary table.
- `apps/api/load/day.js`: the working day and its profiles.
- `apps/api/load/login_storm.js`: the storm and the colleagues.
- `apps/api/app/scripts/load_sessions.py` and `load_storm_check.py`.
- `.github/workflows/load.yml`; decision 065.
