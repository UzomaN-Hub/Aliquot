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

const emptyWork = {
  macroscopy: { appearance: null, note: null },
  microscopy: {
    pus_cells: null,
    red_cells: null,
    epithelial_cells: null,
    yeast_cells: null,
    casts: null,
    crystals: null,
    parasites: null,
    other: null,
  },
  gram_stain: [],
  culture: { result: "pending", media: [], incubated_hours: null, note: null },
  comment: null,
};
const sheet = (status = "received", version = 0, work = emptyWork) => ({
  sample_id: "s1",
  barcode: "261211-0001-MB1",
  section: "microbiology",
  status,
  is_stat: false,
  specimen_name: "Urine (midstream)",
  received_at: "2026-12-11T08:00:00Z",
  due_at: null,
  lab_no: "261211-0001",
  clinical_details: "Dysuria",
  patient_name: "ADE, Bola",
  sex: "F",
  date_of_birth: "1990-01-01",
  tests: [
    {
      test_id: "t1",
      code: "UMCS",
      name: "Urine microscopy, culture and sensitivity",
      status: "in_progress",
      stage: "microscopy",
      version,
      work,
      history: version
        ? [
            {
              version,
              stage: "microscopy",
              entered_by: "Ifeanyi Okeke",
              entered_at: "2026-12-11T09:00:00Z",
            },
          ]
        : [],
    },
  ],
});

function setup() {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Ifeanyi Okeke",
        email: "i@x.example",
        roles: ["lab_scientist"],
        sections: ["microbiology"],
      },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Workbench sampleId="s1" />
    </QueryClientProvider>,
  );
}

const puts = () => fetchMock.mock.calls.filter(([, init]) => init?.method === "PUT");

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Microbiology workbench (decision 057)", () => {
  it("records day one and saves it as the next version", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "PUT"
        ? json(200, sheet("in_progress", 1, JSON.parse(String(init.body)).work))
        : json(200, sheet()),
    );
    setup();
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: /Urine microscopy/ });
    expect(screen.getByText("ADE, Bola", { exact: false })).toBeInTheDocument();
    expect(within(form).getByText("Nothing saved yet.")).toBeInTheDocument();

    await user.type(within(form).getByLabelText("Pus cells"), "20-25 /HPF");
    await user.click(within(form).getByRole("button", { name: "Add what the Gram stain shows" }));
    await user.selectOptions(within(form).getByLabelText("Amount 1"), "many");
    await user.click(within(form).getByLabelText("CLED agar"));
    await user.click(within(form).getByRole("button", { name: "Save work" }));

    await waitFor(() => expect(puts()).toHaveLength(1));
    const body = JSON.parse(String(puts()[0]?.[1]?.body));
    expect(body.expected_version).toBe(0);
    expect(body.work.microscopy.pus_cells).toBe("20-25 /HPF");
    expect(body.work.gram_stain).toEqual([
      { reaction: "neg", shape: "bacilli", arrangement: null, amount: "many" },
    ]);
    expect(body.work.culture.media).toEqual(["CLED agar"]);
    expect(await screen.findByText("Saved as version 1.")).toBeInTheDocument();
  });

  it("someone else saved first: says so and offers their work", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "PUT"
        ? json(409, { code: "changed", message: "Someone saved this test since you opened it." })
        : json(200, sheet()),
    );
    setup();
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: /Urine microscopy/ });
    await user.click(within(form).getByRole("button", { name: "Save work" }));
    expect(await screen.findByText(/Someone saved this test/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Reload their work" })).toBeInTheDocument();
  });

  it("verification waits until every culture is read", async () => {
    fetchMock.mockResolvedValue(json(200, sheet("in_progress", 1)));
    setup();
    expect(await screen.findByRole("button", { name: "Send for verification" })).toBeDisabled();
  });

  it("a released report is read-only here", async () => {
    fetchMock.mockResolvedValue(json(200, sheet("released", 2)));
    setup();
    const form = await screen.findByRole("form", { name: /Urine microscopy/ });
    expect(within(form).getByLabelText("Pus cells")).toBeDisabled();
    expect(within(form).queryByRole("button", { name: "Save work" })).toBeNull();
  });
});
