// Shared by the k6 scripts (decision 065). k6 runs JavaScript, but it isn't Node or a
// browser: `open()` reads files only while the script loads, and each virtual user
// (VU) is its own copy of this module, with its own variables.
import http from "k6/http";
import { check } from "k6";

export const API = __ENV.API_URL || "http://127.0.0.1:8000";
// Deployed environments name the cookie `__Secure-refresh-<lab>`; ENVIRONMENT=local
// (what the load workflow runs, for a real connection pool) drops the prefix.
const COOKIE_PREFIX = __ENV.COOKIE_PREFIX || "";

// A 409 means another user got to that sample first: the API protecting the record,
// not an error. Everything else outside 2xx counts as failed.
http.setResponseCallback(http.expectedStatuses({ min: 200, max: 299 }, 409));

export function loadSessions() {
  return JSON.parse(open(__ENV.SESSIONS));
}

let state = null; // this VU's session: { lab, kind, refresh, access, until }

// This VU's staff member. Each VU has its own session, so token rotation never clashes.
export function me(sessions) {
  if (state === null) {
    // The file lists each lab's staff in order (6 bench, 2 chief, 2 desk). Stepping by
    // 7, which shares no factor with 10 × labs × copies, still uses every session once
    // but mixes the jobs, so even a 5-user smoke run has all three kinds.
    const s = sessions[((__VU - 1) * 7) % sessions.length];
    state = { lab: s.lab, kind: s.kind, refresh: s.token, access: null, until: 0 };
  }
  if (Date.now() > state.until) refresh();
  return state;
}

// Swap the refresh token for a new pair, like the browser does every ~15 minutes.
function refresh() {
  const name = `${COOKIE_PREFIX}refresh-${state.lab}`;
  const res = http.post(`${API}/v1/auth/refresh`, JSON.stringify({ lab: state.lab }), {
    headers: {
      "Content-Type": "application/json",
      "X-CSRF-Protection": "1",
      Cookie: `${name}=${state.refresh}`,
    },
    tags: { name: "auth refresh" },
  });
  check(res, { "refresh ok": (r) => r.status === 200 });
  if (res.status !== 200) return;
  state.access = res.json("access_token");
  state.until = Date.now() + (res.json("expires_in") - 60) * 1000; // a minute early
  const rotated = res.cookies[name];
  if (rotated && rotated.length) state.refresh = rotated[0].value;
}

export function headers(s, extra) {
  return Object.assign(
    { Authorization: `Bearer ${s.access}`, "Content-Type": "application/json" },
    extra || {},
  );
}

// Every write carries an Idempotency-Key, as the web app's do.
export function writeHeaders(s) {
  return headers(s, { "Idempotency-Key": `k6-${__VU}-${__ITER}-${Date.now()}` });
}

export function pick(list) {
  return list[Math.floor(Math.random() * list.length)];
}

// The run's numbers as Markdown, for the workflow's summary page.
export function markdown(data, title) {
  const m = data.metrics;
  const v = (name, key) => (m[name] && m[name].values[key] !== undefined ? m[name].values[key] : null);
  const ms = (x) => (x === null ? "–" : `${x.toFixed(0)} ms`);
  const rows = [
    ["Requests", `${v("http_reqs", "count")} (${(v("http_reqs", "rate") || 0).toFixed(1)}/s)`],
    ["Failed", `${((v("http_req_failed", "rate") || 0) * 100).toFixed(3)}%`],
    ["Median", ms(v("http_req_duration", "med"))],
    ["p95", ms(v("http_req_duration", "p(95)"))],
    ["p99", ms(v("http_req_duration", "p(99)"))],
    ["Slowest", ms(v("http_req_duration", "max"))],
    ["Most users at once", `${v("vus_max", "max")}`],
  ];
  const thresholds = Object.entries(m)
    .filter(([, metric]) => metric.thresholds)
    .flatMap(([name, metric]) =>
      Object.entries(metric.thresholds).map(([rule, r]) => `| \`${name}\` ${rule} | ${r.ok ? "pass" : "**fail**"} |`),
    );
  return [
    `## ${title}`,
    "",
    "| | |",
    "|---|---|",
    ...rows.map(([k, x]) => `| ${k} | ${x} |`),
    "",
    "| Threshold | Result |",
    "|---|---|",
    ...thresholds,
    "",
  ].join("\n");
}
