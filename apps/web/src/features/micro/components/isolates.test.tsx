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

const lists = {
  organisms: [
    { id: "o1", name: "Escherichia coli", gram: "neg", active: true },
    { id: "o2", name: "Staphylococcus aureus", gram: "pos", active: true },
  ],
  antibiotics: [
    { id: "a1", name: "Ceftriaxone", drug_class: "Cephalosporins", active: true },
    { id: "a2", name: "Gentamicin", drug_class: "Aminoglycosides", active: true },
    { id: "a3", name: "Nitrofurantoin", drug_class: "Nitrofurans", active: true },
  ],
  panels: [{ id: "p1", name: "Urine, Gram-negative", active: true, antibiotic_ids: ["a3", "a2"] }],
};

const work = {
  macroscopy: { appearance: "Turbid", note: null },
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
  culture: { result: "growth", media: [], incubated_hours: 24, note: null },
  isolates: [],
  comment: null,
};
const sheet = {
  sample_id: "s1",
  barcode: "261211-0001-MB1",
  section: "microbiology",
  status: "in_progress",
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
      status: "in_progress",
      stage: "culture",
      version: 1,
      work,
      history: [
        {
          version: 1,
          stage: "culture",
          entered_by: "Ifeanyi Okeke",
          entered_at: "2026-12-11T09:00:00Z",
        },
      ],
    },
  ],
};

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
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
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Organisms and sensitivities (decision 058)", () => {
  it("adds an organism, fills a panel in bench order, reads S/I/R and saves", async () => {
    fetchMock.mockImplementation(async (url, init) => {
      if (init?.method === "PUT") return json(200, sheet);
      return json(200, String(url).endsWith("/micro/lists") ? lists : sheet);
    });
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <Workbench sampleId="s1" />
      </QueryClientProvider>,
    );
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Add an organism" }));
    const organism = screen.getByRole("region", { name: "Organism 1" });
    expect(within(organism).getByLabelText("Organism 1")).toHaveValue("o1");
    await user.selectOptions(within(organism).getByLabelText("Antibiotic panel 1"), "p1");
    await user.click(within(organism).getByRole("button", { name: "Use this panel" }));
    const rows = within(organism).getAllByRole("row").slice(1);
    expect(rows.map((r) => within(r).getAllByRole("cell")[0]?.textContent)).toEqual([
      "Nitrofurantoin",
      "Gentamicin",
    ]);
    await user.selectOptions(within(organism).getByLabelText("Nitrofurantoin result"), "S");
    await user.selectOptions(within(organism).getByLabelText("Gentamicin result"), "R");
    await user.type(within(organism).getByLabelText("Nitrofurantoin zone in mm"), "22");
    await user.click(screen.getByRole("button", { name: "Save work" }));

    await waitFor(() =>
      expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(true),
    );
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    const saved = JSON.parse(String(put?.[1]?.body)).work.isolates;
    expect(saved).toHaveLength(1);
    expect(saved[0].organism_id).toBe("o1");
    expect(saved[0].panel).toBe("Urine, Gram-negative");
    expect(saved[0].susceptibilities).toEqual([
      { antibiotic_id: "a3", antibiotic: "Nitrofurantoin", result: "S", zone_mm: 22, mic: null },
      { antibiotic_id: "a2", antibiotic: "Gentamicin", result: "R", zone_mm: null, mic: null },
    ]);
  });

  it("no organisms in the lab's list yet: says who sets them up", async () => {
    fetchMock.mockImplementation(async (url) =>
      json(
        200,
        String(url).endsWith("/micro/lists")
          ? { organisms: [], antibiotics: [], panels: [] }
          : sheet,
      ),
    );
    const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={client}>
        <Workbench sampleId="s1" />
      </QueryClientProvider>,
    );
    expect(await screen.findByText(/Ask your Manager to load them/)).toBeInTheDocument();
  });
});
