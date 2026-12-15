// Login storm (TESTING.md §9 and its note, decision 065).
//
//   k6 run -e SESSIONS=sessions.json login_storm.js
//
// 10,000 sign-in attempts in 60 seconds (about 167 a second): half with the right
// password, half wrong, spread over every perf lab. Each sign-in costs ~50–100 ms of
// CPU on purpose (Argon2), so one instance can't serve them all. What must hold:
// 1. The API stays up and colleagues keep working (the "colleagues" scenario).
// 2. Extra attempts get a clean 429, never a crash or a timeout: only 200, 401 and 429
//    are allowed answers.
// 3. No partial sessions: afterwards, `load_storm_check` compares the sessions in the
//    database with the sign-ins k6 saw succeed.
// 4. The throughput is recorded, for the scaling plan in docs/performance.md.
import http from "k6/http";
import { check, sleep } from "k6";
import { Counter } from "k6/metrics";
import { API, headers, loadSessions, markdown, me, pick } from "./lib.js";

const data = loadSessions();
const signedIn = new Counter("signed_in");
const refused = new Counter("rate_limited");
const unexpected = new Counter("unexpected_answers");

export const options = {
  scenarios: {
    storm: {
      executor: "constant-arrival-rate",
      rate: 167,
      timeUnit: "1s",
      duration: "60s",
      preAllocatedVUs: 300,
      maxVUs: 1500,
      exec: "storm",
      tags: { scenario: "storm" },
    },
    // Colleagues who were already signed in keep reading their screens meanwhile.
    colleagues: {
      executor: "constant-vus",
      vus: 40,
      duration: "90s",
      exec: "colleague",
      tags: { scenario: "colleagues" },
    },
  },
  thresholds: {
    unexpected_answers: ["count==0"],
    "http_req_failed{scenario:colleagues}": ["rate<0.01"],
    "http_req_duration{scenario:colleagues}": ["p(95)<1000"],
  },
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};

export function storm() {
  const who = pick(data.storm);
  const right = Math.random() < 0.5;
  const res = http.post(
    `${API}/v1/auth/sign-in`,
    JSON.stringify({ lab: who.lab, email: who.email, password: right ? data.password : "wrong-password-k6" }),
    {
      headers: { "Content-Type": "application/json" },
      tags: { name: "sign-in" },
      // A refusal is the defence working, not a failure.
      responseCallback: http.expectedStatuses(200, 401, 429),
      timeout: "30s",
    },
  );
  if (res.status === 200) signedIn.add(1);
  else if (res.status === 429) refused.add(1);
  else if (res.status !== 401) unexpected.add(1, { status: String(res.status) });
  check(res, { "a clean answer (200, 401 or 429)": (r) => [200, 401, 429].includes(r.status) });
}

export function colleague() {
  const s = me(data.sessions);
  if (!s.access) {
    sleep(1);
    return;
  }
  const path = s.kind === "desk" ? "/v1/home/front-desk" : "/v1/samples/worklist?section=chem_path";
  const res = http.get(`${API}${path}`, { headers: headers(s), tags: { name: "colleague screen" } });
  check(res, { "colleague still served": (r) => r.status === 200 });
  sleep(1 + Math.random() * 2);
}

export function handleSummary(result) {
  const m = result.metrics;
  const count = (name) => (m[name] ? m[name].values.count : 0);
  const text =
    markdown(result, "Login storm: 10,000 sign-in attempts in 60 s") +
    [
      "| Sign-in outcome | Count |",
      "|---|---|",
      `| Signed in | ${count("signed_in")} |`,
      `| Refused, too many attempts (429) | ${count("rate_limited")} |`,
      `| Anything else (must be 0) | ${count("unexpected_answers")} |`,
      "",
    ].join("\n");
  const out = { stdout: text };
  if (__ENV.SUMMARY) out[__ENV.SUMMARY] = text;
  // For load_storm_check: how many sessions the database should now hold.
  if (__ENV.COUNTS) out[__ENV.COUNTS] = JSON.stringify({ signed_in: count("signed_in") });
  return out;
}
