// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { CatalogueList } from "./catalogue-list";
import { TestEditor } from "./test-editor";

const fetchMock = vi.fn<typeof fetch>();
const TEST_ID = "01936f3e-0000-7000-8000-0000000000aa";
const K_ID = "01936f3e-0000-7000-8000-0000000000bb";

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const summary = {
  id: TEST_ID,
  section: "chem_path",
  code: "EUCR",
  name: "Electrolytes, urea and creatinine (E/U/Cr)",
  specimen: "Serum",
  price_kobo: null,
  tat_minutes: 240,
  active: true,
  parameter_count: 1,
};
const detail = {
  ...summary,
  container: "Plain or gel tube (red or yellow top)",
  parameters: [
    {
      id: K_ID,
      code: "K",
      name: "Potassium",
      unit: "mmol/L",
      decimals: 1,
      value_type: "numeric",
      formula: null,
      ranges: [
        {
          sex: "any",
          age_min_days: 6570,
          age_max_days: null,
          low: 3.5,
          high: 5.1,
          critical_low: 2.8,
          critical_high: 6.2,
        },
      ],
    },
  ],
};

function setup(ui: ReactNode, roles: ("manager" | "front_desk")[] = ["manager"]) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: { id: "u1", fullName: "Ifeoma Adeyemi", email: "i@x.example", roles, sections: [] },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function lastCall(method: string) {
  const call = [...fetchMock.mock.calls].reverse().find(([, init]) => init?.method === method);
  if (!call) throw new Error(`no ${method} call`);
  return { url: String(call[0]), body: JSON.parse(String(call[1]?.body ?? "null")) as unknown };
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("CatalogueList", () => {
  it("empty: a Manager copies the defaults in", async () => {
    let loaded = false;
    fetchMock.mockImplementation(async (input, init) => {
      if (init?.method === "POST") {
        loaded = true;
        return json(200, { added: ["EUCR"], already_there: [] });
      }
      return json(200, loaded ? [summary] : []);
    });
    setup(<CatalogueList />);

    await userEvent.click(await screen.findByRole("button", { name: "Copy the default tests" }));

    expect(await screen.findByRole("link", { name: /E\/U\/Cr/ })).toBeInTheDocument();
    expect(lastCall("POST").url).toBe("/api/v1/catalogue/defaults");
    // Unpriced tests are called out, in words, not colour alone.
    expect(screen.getByText(/1 test has no price yet/)).toBeInTheDocument();
    expect(screen.getByText("Not set")).toBeInTheDocument();
  });

  it("empty, not a Manager: told who sets it up, no button", async () => {
    fetchMock.mockResolvedValue(json(200, []));
    setup(<CatalogueList />, ["front_desk"]);
    expect(await screen.findByText(/Your lab manager sets up the catalogue/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Copy the default tests" })).toBeNull();
  });
});

describe("TestEditor", () => {
  it("shows ranges with CL/CH letters and sends the price in kobo", async () => {
    fetchMock.mockImplementation(async (_input, init) =>
      json(200, init?.method === "PATCH" ? { ...detail, price_kobo: 250050 } : detail),
    );
    setup(<TestEditor id={TEST_ID} />);

    const row = (await screen.findByText(/any sex, 18 y and over/i)).closest("tr")!;
    expect(within(row).getByText("3.5 – 5.1")).toBeInTheDocument();
    expect(within(row).getByText("< 2.8")).toBeInTheDocument();
    expect(screen.getByText("CL")).toBeInTheDocument();

    const price = screen.getByLabelText("Price (₦)");
    await userEvent.type(price, "2,500.50");
    await userEvent.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(lastCall("PATCH").body).toMatchObject({ price_kobo: 250050, tat_minutes: 240 });
  });

  it("ranges: a children's row is sent in days, the empty limits as null", async () => {
    fetchMock.mockImplementation(async () => json(200, detail));
    const user = userEvent.setup();
    setup(<TestEditor id={TEST_ID} />);

    await user.click(await screen.findByRole("button", { name: "Edit ranges" }));
    const dialog = await screen.findByRole("dialog");
    await user.click(within(dialog).getByRole("button", { name: "Add a row" }));
    await user.clear(within(dialog).getByLabelText("Row 2: from age"));
    await user.type(within(dialog).getByLabelText("Row 2: from age"), "1");
    await user.type(within(dialog).getByLabelText("Row 2: to age"), "18");
    await user.type(within(dialog).getByLabelText("Row 2: low"), "3.4");
    await user.type(within(dialog).getByLabelText("Row 2: high"), "4.7");
    await user.click(within(dialog).getByRole("button", { name: "Save ranges" }));

    await vi.waitFor(() =>
      expect(lastCall("PUT").url).toBe(`/api/v1/catalogue/parameters/${K_ID}/ranges`),
    );
    expect(lastCall("PUT").body).toEqual({
      ranges: [
        {
          sex: "any",
          age_min_days: 6570,
          age_max_days: null,
          low: 3.5,
          high: 5.1,
          critical_low: 2.8,
          critical_high: 6.2,
        },
        {
          sex: "any",
          age_min_days: 365,
          age_max_days: 6570,
          low: 3.4,
          high: 4.7,
          critical_low: null,
          critical_high: null,
        },
      ],
    });
  });

  it("read-only for staff who aren't Managers", async () => {
    fetchMock.mockResolvedValue(json(200, detail));
    setup(<TestEditor id={TEST_ID} />, ["front_desk"]);
    expect(await screen.findByText("Not set")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Edit ranges" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Save changes" })).toBeNull();
  });
});
