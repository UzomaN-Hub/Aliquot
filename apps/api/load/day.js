// A lab's working day under load (TESTING.md §9, decision 065).
//
//   k6 run -e SESSIONS=sessions.json -e PROFILE=load day.js
//
// Each virtual user is one staff member doing their real job, with pauses to think:
// - Lab Scientists: their Home, the worklist, open a sample, save its values;
// - Chief Scientists: the verification queue, open a sample, verify and release it;
// - Front Desk: their Home, search for a patient, open the patient and their requests.
//
// PROFILE picks the shape (TESTING.md §9):
// - load:   200 staff for DURATION (default 30m). p95 < 200 ms, failures < 0.1%.
// - soak:   the same for DURATION (default 4h): look for slowing down over time.
// - stress: keep adding staff up to 2,000 to find the breaking point (recorded, not failed).
// - spike:  50 staff, then 2,000 within 30 s, then back to 50: does it recover?
// - smoke:  5 staff for a minute, to check the scripts themselves.
import http from "k6/http";
import { check, group, sleep } from "k6";
import exec from "k6/execution";
import { API, headers, loadSessions, markdown, me, pick, writeHeaders } from "./lib.js";

const data = loadSessions();
const sessions = data.sessions;
const PROFILE = __ENV.PROFILE || "load";

const PROFILES = {
  // A minute with 5 staff: proves the scripts work before a long run.
  smoke: {
    stages: [
      { duration: "15s", target: 5 },
      { duration: "45s", target: 5 },
    ],
    thresholds: {
      http_req_duration: ["p(95)<200"],
      http_req_failed: ["rate<0.001"],
    },
  },
  load: {
    stages: [
      { duration: "2m", target: 200 },
      { duration: __ENV.DURATION || "30m", target: 200 },
      { duration: "1m", target: 0 },
    ],
    thresholds: {
      http_req_duration: ["p(95)<200"],
      http_req_failed: ["rate<0.001"],
    },
  },
  soak: {
    stages: [
      { duration: "2m", target: 200 },
      { duration: __ENV.DURATION || "4h", target: 200 },
      { duration: "1m", target: 0 },
    ],
    thresholds: {
      http_req_duration: ["p(95)<200"],
      http_req_failed: ["rate<0.001"],
    },
  },
  stress: {
    stages: [
      { duration: "3m", target: 200 },
      { duration: "3m", target: 500 },
      { duration: "3m", target: 1000 },
      { duration: "3m", target: 1500 },
      { duration: "3m", target: 2000 },
      { duration: "2m", target: 0 },
    ],
    // Finding the limit is the point: thresholds record it, they don't fail the run.
    thresholds: {
      http_req_duration: [{ threshold: "p(95)<200", abortOnFail: false }],
      http_req_failed: [{ threshold: "rate<0.001", abortOnFail: false }],
    },
  },
  spike: {
    stages: [
      { duration: "2m", target: 50 },
      { duration: "30s", target: 2000 },
      { duration: "1m", target: 2000 },
      { duration: "30s", target: 50 },
      { duration: "3m", target: 50 }, // recovery: back to normal within 2 minutes?
      { duration: "30s", target: 0 },
    ],
    thresholds: {
      // Only the calm after the storm must be healthy again.
      "http_req_duration{phase:recovery}": ["p(95)<200"],
      "http_req_failed{phase:recovery}": ["rate<0.001"],
    },
  },
};

const chosen = PROFILES[PROFILE];
if (!chosen) throw new Error(`Unknown PROFILE ${PROFILE}`);

export const options = {
  scenarios: {
    staff: { executor: "ramping-vus", startVUs: 0, stages: chosen.stages, gracefulRampDown: "30s" },
  },
  thresholds: chosen.thresholds,
  summaryTrendStats: ["med", "p(95)", "p(99)", "max"],
};

// Spike: the jump ends 4 minutes in. TESTING.md allows 2 minutes to recover, so
// requests from 6 minutes on are "recovery" and must be healthy again.
const RECOVERY_FROM_MS = (2 * 60 + 30 + 60 + 30 + 2 * 60) * 1000;
function tags(name) {
  const t = { name };
  if (PROFILE === "spike") {
    const since = Date.now() - exec.scenario.startTime;
    t.phase = since >= RECOVERY_FROM_MS ? "recovery" : "spike";
  }
  return t;
}

function get(s, path, name) {
  return http.get(`${API}${path}`, { headers: headers(s), tags: tags(name) });
}

function bench(s) {
  group("bench", () => {
    get(s, "/v1/home/bench", "home bench");
    const list = get(s, "/v1/samples/worklist?section=chem_path", "worklist");
    if (!check(list, { "worklist ok": (r) => r.status === 200 })) return;
    const items = list.json("items");
    if (!items.length) return;
    const sample = pick(items);
    sleep(2 + Math.random() * 3); // reading the list
    const sheet = get(s, `/v1/results/sample/${sample.id}`, "entry sheet");
    if (sheet.status !== 200) return;
    const tests = sheet.json("tests").map((t) => ({
      test_id: t.id,
      values: t.parameters
        .filter((p) => !p.formula)
        .map((p) => ({ parameter_id: p.id, value: (3 + Math.random() * 140).toFixed(1) })),
    }));
    sleep(5 + Math.random() * 10); // typing the values
    const saved = http.put(`${API}/v1/results/sample/${sample.id}`, JSON.stringify({ tests }), {
      headers: writeHeaders(s),
      tags: tags("save results"),
    });
    check(saved, { "saved (or taken by a colleague)": (r) => r.status === 200 || r.status === 409 });
  });
}

function chief(s) {
  group("chief", () => {
    const queue = get(s, "/v1/samples/verification?section=chem_path", "verification queue");
    if (!check(queue, { "queue ok": (r) => r.status === 200 })) return;
    const items = queue.json("items");
    if (!items.length) return;
    const sample = pick(items);
    get(s, `/v1/results/sample/${sample.id}`, "entry sheet");
    sleep(5 + Math.random() * 10); // checking the values
    const verified = http.post(`${API}/v1/results/sample/${sample.id}/verify`, null, {
      headers: writeHeaders(s),
      tags: tags("verify"),
    });
    check(verified, { "verified (or by a colleague)": (r) => r.status === 200 || r.status === 409 });
  });
}

function desk(s) {
  group("front desk", () => {
    get(s, "/v1/home/front-desk", "home front desk");
    sleep(2 + Math.random() * 3);
    // Patient names are PERF<n> in the seed: search a random one, as reception would.
    const query = `PERF${Math.floor(1 + Math.random() * 2000)}`;
    const found = http.post(`${API}/v1/patients/search`, JSON.stringify({ query }), {
      headers: headers(s),
      tags: tags("patient search"),
    });
    if (!check(found, { "search ok": (r) => r.status === 200 })) return;
    const patients = found.json();
    if (!patients.length) return;
    const patient = pick(patients);
    get(s, `/v1/patients/${patient.id}`, "patient");
    get(s, `/v1/requests/for-patient/${patient.id}`, "patient requests");
  });
}

export default function () {
  const s = me(sessions);
  if (!s.access) {
    sleep(5);
    return;
  }
  if (s.kind === "bench") bench(s);
  else if (s.kind === "chief") chief(s);
  else desk(s);
  sleep(3 + Math.random() * 7); // between tasks
}

export function handleSummary(result) {
  const out = { stdout: markdown(result, `Working day: ${PROFILE}`) };
  if (__ENV.SUMMARY) out[__ENV.SUMMARY] = out.stdout;
  return out;
}
