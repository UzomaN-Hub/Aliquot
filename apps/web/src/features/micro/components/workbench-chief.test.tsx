// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { Workbench } from "./workbench";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const work = {
  macroscopy: { appearance: "Turbid", note: null },
  microscopy: {
    pus_cells: "20-25 /HPF",
    red_cells: null,
    epithelial_cells: null,
    yeast_cells: null,
    casts: null,
    crystals: null,
    parasites: null,
    other: null,
  },
  gram_stain: [],
  culture: { result: "no_growth", media: [], incubated_hours: 48, note: null },
  isolates: [],
  comment: null,
};
const sheet = (status: string, testStatus = "in_progress", released = false) => ({
  sample_id: "s1",
  barcode: "261211-0001-MB1",
  section: "microbiology",
  status,
  is_stat: false,
  specimen_name: "Urine (midstream)",
  received_at: null,
  due_at: null,
  lab_no: "261211-0001",
  clinical_details: null,
  patient_name: "ADE, Bola",
  sex: "F",
  date_of_birth: "1990-01-01",
  tests: [
    {
      test_id: "t1",
      code: "UMCS",
      name: "Urine microscopy, culture and sensitivity",
      status: testStatus,
      stage: "culture",
      version: 2,
      work,
      history: [
        {
          version: 2,
          stage: "culture",
          entered_by: "Ifeanyi Okeke",
          entered_at: "2026-12-11T09:00:00Z",
          reason: null,
        },
      ],
      preliminary_at: null,
      preliminary_by: null,
      verified_by: released ? "Chukwuma Eze" : null,
      released_at: released ? "2026-12-11T10:00:00Z" : null,
    },
  ],
});

let current = sheet("resulted");

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  fetchMock.mockImplementation(async (url, init) => {
    const path = String(url);
    if (path.includes("/reports/")) return json(200, { items: [], pending: true, failed: false });
    if (init?.method === "POST" && path.endsWith("/release")) {
      current = sheet("released", "final", true);
      return json(200, current);
    }
    if (init?.method === "PUT" && path.endsWith("/amend"))
      return json(200, sheet("released", "amended", true));
    return json(200, current);
  });
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u2",
        fullName: "Chukwuma Eze",
        email: "c@x.example",
        roles: ["chief_scientist"],
        sections: ["microbiology"],
      },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

function show() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={client}>
      <Workbench sampleId="s1" />
    </QueryClientProvider>,
  );
}

const calls = (method: string, end: string) =>
  fetchMock.mock.calls.filter(
    ([url, init]) => init?.method === method && String(url).endsWith(end),
  );

describe("The Chief Scientist on the workbench (decision 059)", () => {
  it("verifies and releases a culture sent for verification", async () => {
    current = sheet("resulted");
    show();
    const user = userEvent.setup();
    const panel = await screen.findByRole("region", { name: "Chief Scientist" });
    // Saving is secondary while verifying: one main action on the screen.
    expect(screen.getByRole("button", { name: "Save work" })).not.toHaveClass("bg-primary");
    await user.click(within(panel).getByRole("button", { name: "Verify and release" }));
    await waitFor(() => expect(calls("POST", "/release")).toHaveLength(1));
    expect(await screen.findByText(/Released by Chukwuma Eze/)).toBeInTheDocument();
    expect(screen.getByRole("region", { name: "Reports" })).toBeInTheDocument();
  });

  it("sends a preliminary report while the culture grows", async () => {
    current = sheet("in_progress");
    show();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Send a preliminary report" }));
    await waitFor(() => expect(calls("POST", "/preliminary")).toHaveLength(1));
  });

  it("amends a released report only with a reason", async () => {
    current = sheet("released", "final", true);
    show();
    const user = userEvent.setup();
    expect(screen.queryByRole("region", { name: "Chief Scientist" })).toBeNull();
    await user.click(await screen.findByRole("button", { name: "Amend this report" }));
    await user.click(screen.getByRole("button", { name: "Save the amendment" }));
    expect(await screen.findByText("Give the reason for the amendment.")).toBeInTheDocument();
    expect(calls("PUT", "/amend")).toHaveLength(0);

    await user.type(screen.getByLabelText("Reason for the amendment"), "Pus cells miscounted");
    await user.click(screen.getByRole("button", { name: "Save the amendment" }));
    await waitFor(() => expect(calls("PUT", "/amend")).toHaveLength(1));
    const body = JSON.parse(String(calls("PUT", "/amend")[0]?.[1]?.body));
    expect(body).toMatchObject({ expected_version: 2, reason: "Pus cells miscounted" });
  });
});
