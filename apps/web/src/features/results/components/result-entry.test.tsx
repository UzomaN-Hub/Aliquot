// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { ResultEntry } from "./result-entry";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const id = (n: number) => `01936f3e-0000-7000-8000-0000000000${String(n).padStart(2, "0")}`;
const param = (n: number, code: string, name: string, extra: Record<string, unknown> = {}) => ({
  id: id(n),
  code,
  name,
  unit: "mmol/L",
  decimals: 0,
  value_type: "numeric",
  choices: null,
  formula: null,
  range: null,
  range_note: null,
  current: null,
  calc_note: null,
  ...extra,
});
const range = (low: number | null, high: number | null, cl: number | null, ch: number | null) => ({
  low,
  high,
  critical_low: cl,
  critical_high: ch,
});

const sheet = {
  sample_id: id(90),
  barcode: "261205-0001-CP1",
  section: "chem_path",
  status: "received",
  is_stat: true,
  lab_no: "261205-0001",
  clinical_details: "Weakness",
  received_at: "2026-12-05T09:00:00Z",
  due_at: "2026-12-05T13:00:00Z",
  patient: {
    name: "EZE, Obi",
    sex: "M",
    date_of_birth: "1966-03-10",
    dob_estimated: false,
    age_days: 22000,
    age_years: 60,
  },
  tests: [
    {
      id: id(80),
      code: "EUCR",
      name: "Electrolytes, urea and creatinine (E/U/Cr)",
      status: "pending",
      parameters: [
        param(1, "NA", "Sodium", { range: range(135, 145, 120, 160) }),
        param(2, "K", "Potassium", { decimals: 1, range: range(3.5, 5.1, 2.8, 6.2) }),
        param(3, "CL", "Chloride", { range: range(98, 107, null, null) }),
        param(4, "HCO3", "Bicarbonate", { range: range(22, 29, 10, 40) }),
        param(5, "AGAP", "Anion gap", {
          formula: "anion_gap",
          range: range(8, 16, null, null),
          calc_note: "Needs sodium, chloride and bicarbonate.",
        }),
      ],
    },
  ],
  can_edit: true,
};

function setup() {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Chidinma Eze",
        email: "c@x.example",
        roles: ["lab_scientist"],
        sections: ["chem_path"],
      },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <ResultEntry sampleId={sheet.sample_id} />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("ResultEntry (decision 037)", () => {
  it("flags as you type, warns on a critical, calculates, and Enter moves on", async () => {
    fetchMock.mockImplementation(async () => json(200, sheet));
    const user = userEvent.setup();
    setup();

    const potassium = await screen.findByLabelText("Potassium result");
    expect(screen.getByRole("heading", { name: "EZE, Obi" })).toBeInTheDocument();
    expect(screen.getByText("STAT")).toBeInTheDocument();

    await user.type(potassium, "6.53");
    const row = potassium.closest("tr")!;
    expect(within(row).getByText("Critical high")).toBeInTheDocument(); // 6.5 ≥ 6.2, read aloud
    expect(within(row).getByText("CH↑")).toBeInTheDocument(); // letters, not colour alone
    expect(screen.getByText(/Critical\. Phone the requesting doctor now/)).toBeInTheDocument();

    await user.type(screen.getByLabelText("Sodium result"), "140{Enter}");
    expect(potassium).toHaveFocus(); // the next field in the grid
    await user.type(screen.getByLabelText("Chloride result"), "104");
    await user.type(screen.getByLabelText("Bicarbonate result"), "24");
    expect(screen.getByLabelText("Anion gap result")).toHaveTextContent("12");
  });

  it("saves only what was typed and shows what the server stored", async () => {
    const stored = structuredClone(sheet);
    stored.status = "in_progress";
    stored.tests[0]!.parameters[0]!.current = {
      value: "140",
      flag: "N",
      version: 1,
      entered_at: "2026-12-05T09:10:00Z",
    } as never;
    fetchMock.mockImplementation(async (_input, init) =>
      init?.method === "PUT" ? json(200, stored) : json(200, sheet),
    );
    const user = userEvent.setup();
    setup();

    await user.type(await screen.findByLabelText("Sodium result"), "140");
    await user.click(screen.getByRole("button", { name: "Save results" }));

    expect(await screen.findByText("Saved. 3 results still to enter.")).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toEqual({
      tests: [{ test_id: id(80), values: [{ parameter_id: id(1), value: "140" }] }],
    });
    expect(screen.getByLabelText("Sodium result")).toHaveValue("140");
  });

  it("shows the server's refusal under the field it names", async () => {
    fetchMock.mockImplementation(async (_input, init) =>
      init?.method === "PUT"
        ? json(422, {
            code: "invalid_value",
            message: "Sodium: that number is out of range.",
            field: `value:${id(1)}`,
          })
        : json(200, sheet),
    );
    const user = userEvent.setup();
    setup();
    await user.type(await screen.findByLabelText("Sodium result"), "99999999999");
    await user.click(screen.getByRole("button", { name: "Save results" }));

    const note = await screen.findByText("Sodium: that number is out of range.");
    const row = screen.getByLabelText("Sodium result").closest("tr")!;
    expect(row).toContainElement(note); // right under its own box
    expect(screen.getByLabelText("Sodium result")).toHaveAttribute("aria-invalid", "true");
  });

  it("a sample not yet received can't take results", async () => {
    fetchMock.mockImplementation(async () =>
      json(200, { ...sheet, status: "collected", can_edit: false }),
    );
    setup();
    expect(
      await screen.findByText("Results can be entered once this sample is received at reception."),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Save results" })).toBeNull();
    expect(screen.getByLabelText("Sodium result")).toBeDisabled();
  });

  it("no range for the patient: says so, and shows no flag", async () => {
    const child = structuredClone(sheet);
    child.tests[0]!.parameters[0]!.range = null as never;
    child.tests[0]!.parameters[0]!.range_note = "No reference range" as never;
    fetchMock.mockImplementation(async () => json(200, child));
    const user = userEvent.setup();
    setup();
    await user.type(await screen.findByLabelText("Sodium result"), "180");
    const row = screen.getByLabelText("Sodium result").closest("tr")!;
    expect(within(row).getByText("No range for this age")).toBeInTheDocument();
    expect(within(row).queryByText(/High|Critical/)).toBeNull();
  });
});

describe("Amend (decision 039)", () => {
  function released() {
    const sheetReleased = structuredClone(sheet);
    sheetReleased.status = "released";
    sheetReleased.can_edit = false;
    (sheetReleased as Record<string, unknown>).can_amend = true;
    sheetReleased.tests[0]!.parameters[1]!.current = {
      value: "6.5",
      flag: "CH",
      version: 1,
      entered_at: "2026-12-05T09:10:00Z",
    } as never;
    return sheetReleased;
  }

  function setupAmend() {
    useSessionStore.setState({
      session: {
        accessToken: "token",
        expiresAt: Date.now() + 10 * 60_000,
        user: {
          id: "u1",
          fullName: "Tunde Bakare",
          email: "t@x.example",
          roles: ["chief_scientist"],
          sections: ["chem_path"],
        },
        lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
      },
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    return render(
      <QueryClientProvider client={client}>
        <ResultEntry sampleId={sheet.sample_id} mode="amend" />
      </QueryClientProvider>,
    );
  }

  it("needs a reason, then sends the changed values with it", async () => {
    const before = released();
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === "POST" && String(input).endsWith("/amend")
        ? json(200, { ...before, amended: true })
        : json(200, before),
    );
    const user = userEvent.setup();
    setupAmend();

    const potassium = await screen.findByLabelText("Potassium result");
    expect(potassium).toBeEnabled();
    await user.clear(potassium);
    await user.type(potassium, "4.3");
    await user.click(screen.getByRole("button", { name: "Save amendment" }));
    expect(screen.getByText("Say why the result is amended.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Reason for the amendment"), "Wrong tube entered");
    await user.click(screen.getByRole("button", { name: "Save amendment" }));

    expect(await screen.findByText(/^Amended\. The old values are kept/)).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/amend"));
    const body = JSON.parse(String(call?.[1]?.body));
    expect(body.reason).toBe("Wrong tube entered");
    expect(body.tests[0].values).toContainEqual({ parameter_id: id(2), value: "4.3" });
  });

  it("someone who can't amend sees it read-only", async () => {
    const before = released();
    (before as Record<string, unknown>).can_amend = false;
    fetchMock.mockImplementation(async () => json(200, before));
    setupAmend();
    expect(await screen.findByText(/Only released results can be amended/)).toBeInTheDocument();
    expect(screen.getByLabelText("Potassium result")).toBeDisabled();
    expect(screen.queryByRole("button", { name: "Save amendment" })).toBeNull();
  });
});
