// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { ReviewSheet } from "./review-sheet";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const id = (n: number) => `01936f3e-0000-7000-8000-0000000000${String(n).padStart(2, "0")}`;

const potassium = {
  id: id(2),
  code: "K",
  name: "Potassium",
  unit: "mmol/L",
  decimals: 1,
  value_type: "numeric",
  choices: null,
  formula: null,
  range: { low: 3.5, high: 5.1, critical_low: 2.8, critical_high: 6.2 },
  range_note: null,
  current: { value: "6.5", flag: "CH", version: 1, entered_at: "2026-12-05T09:10:00Z" },
  calc_note: null,
  previous: { value: "3.9", flag: "N", unit: "mmol/L", released_at: "2026-11-20T10:00:00Z" },
};
const sheet = {
  sample_id: id(90),
  barcode: "261205-0001-CP1",
  section: "chem_path",
  status: "resulted",
  is_stat: false,
  lab_no: "261205-0001",
  clinical_details: null,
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
      status: "entered",
      parameters: [potassium],
    },
  ],
  can_edit: true,
  can_verify: true,
  entered_by: ["Chidinma Eze"],
  entered_at: "2026-12-05T09:10:00Z",
  verified_by: null,
  released_at: null,
  sent_back: null,
};

function setup() {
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
      <ReviewSheet sampleId={sheet.sample_id} />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("ReviewSheet (decision 038)", () => {
  it("shows values, flags, ranges, the previous value and who entered them", async () => {
    fetchMock.mockImplementation(async () => json(200, sheet));
    setup();
    const row = (await screen.findByText("Potassium")).closest("tr")!;
    expect(row).toHaveTextContent("6.5");
    expect(within(row).getByText("Critical high")).toBeInTheDocument();
    expect(row).toHaveTextContent("3.5–5.1");
    expect(row).toHaveTextContent("3.9"); // previous, for comparison
    expect(screen.getByText(/Entered by Chidinma Eze/)).toBeInTheDocument();
  });

  it("verify and release, then says who verified", async () => {
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === "POST" && String(input).endsWith("/verify")
        ? json(200, {
            ...sheet,
            status: "released",
            can_verify: false,
            can_edit: false,
            verified_by: "Tunde Bakare",
            released_at: "2026-12-05T10:00:00Z",
          })
        : json(200, sheet),
    );
    const user = userEvent.setup();
    setup();
    await user.click(await screen.findByRole("button", { name: "Verify and release" }));

    expect(
      await screen.findByText(/Verified and released\. Verified by Tunde Bakare/),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: "Verify and release" })).toBeNull();
  });

  it("sending back needs a note, and sends it", async () => {
    fetchMock.mockImplementation(async (input, init) =>
      init?.method === "POST" && String(input).endsWith("/send-back")
        ? json(200, { ...sheet, status: "in_progress", can_verify: false, sent_back: "Recheck K" })
        : json(200, sheet),
    );
    const user = userEvent.setup();
    setup();
    await user.click(await screen.findByRole("button", { name: "Send back to the bench" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Send back" }));
    expect(within(dialog).getByText("Say what to check or redo.")).toBeInTheDocument();

    await user.type(within(dialog).getByLabelText("Note for the bench"), "Recheck K");
    await user.click(within(dialog).getByRole("button", { name: "Send back" }));

    expect(await screen.findByText("Sent back to the bench: Recheck K")).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/send-back"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ comment: "Recheck K" });
  });

  it("someone who can't verify sees the results without the buttons", async () => {
    fetchMock.mockImplementation(async () => json(200, { ...sheet, can_verify: false }));
    setup();
    await screen.findByText("Potassium");
    expect(screen.queryByRole("button", { name: "Verify and release" })).toBeNull();
  });
});

describe("ReviewSheet after an amendment (decision 039)", () => {
  it("shows the new value, what it replaced and why, and the Amend link", async () => {
    const amendedSheet = {
      ...sheet,
      status: "released",
      can_verify: false,
      can_amend: true,
      amended: true,
      verified_by: "Tunde Bakare",
      released_at: "2026-12-05T10:00:00Z",
      tests: [
        {
          ...sheet.tests[0]!,
          status: "amended",
          parameters: [
            {
              ...potassium,
              current: {
                value: "4.3",
                flag: "N",
                version: 2,
                entered_at: "2026-12-05T11:00:00Z",
                amend_reason: "Wrong tube entered",
                was: "6.5",
              },
            },
          ],
        },
      ],
    };
    fetchMock.mockImplementation(async () => json(200, amendedSheet));
    setup();
    const row = (await screen.findByText("Potassium")).closest("tr")!;
    expect(row).toHaveTextContent("4.3");
    expect(row).toHaveTextContent("was 6.5");
    expect(screen.getByText("Reason for amendment: Wrong tube entered")).toBeInTheDocument();
    expect(screen.getByText(/Amended after release/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Amend results" })).toHaveAttribute(
      "href",
      `/l/tavnit/samples/${sheet.sample_id}/amend`,
    );
  });
});
