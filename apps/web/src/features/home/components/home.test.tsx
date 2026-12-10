// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Role } from "@/features/auth/schemas";
import { useSessionStore } from "@/stores/session";

import { Home } from "./home";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const home = {
  ready: [
    {
      sample_id: "s1",
      barcode: "261210-0002-CP1",
      request_id: "r1",
      lab_no: "261210-0002",
      patient_name: "EZE, Chidinma",
      has_phone: true,
      section: "chem_path",
      tests: ["FBS"],
      released_at: "2026-12-10T09:00:00Z",
      link_made_at: "2026-12-10T09:30:00Z",
    },
    {
      sample_id: "s2",
      barcode: "261210-0003-HA1",
      request_id: "r2",
      lab_no: "261210-0003",
      patient_name: "BELLO, Musa",
      has_phone: false,
      section: "haematology",
      tests: ["FBC"],
      released_at: "2026-12-10T08:00:00Z",
      link_made_at: null,
    },
  ],
  to_collect: [],
  to_pay: [
    {
      request_id: "r3",
      lab_no: "261210-0004",
      patient_name: "OKON, Grace",
      amount_kobo: 150000,
      since: "2026-12-10T07:00:00Z",
    },
  ],
  ready_days: 3,
};

function setup(roles: Role[], sections: ("chem_path" | "haematology")[] = []) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: { id: "u1", fullName: "Grace Etim", email: "g@x.example", roles, sections },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Home />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Front Desk's Home (decision 053)", () => {
  it("lists results to give out with Print and Result link, and who still has to pay", async () => {
    fetchMock.mockResolvedValue(json(200, home));
    setup(["front_desk"]);

    const ready = await screen.findByRole("region", { name: /Results ready to give out \(2\)/ });
    const first = within(ready).getByRole("listitem", { name: /EZE, Chidinma/ });
    expect(within(first).getByRole("link", { name: "Print report" })).toHaveAttribute(
      "href",
      "/l/starklabs/samples/s1/report/latest?request=r1",
    );
    expect(within(first).getByRole("button", { name: "Result link" })).toBeInTheDocument();
    expect(within(first).getByText(/Link made/)).toBeInTheDocument();
    // No phone, no link: it says what to do instead.
    const second = within(ready).getByRole("listitem", { name: /BELLO, Musa/ });
    expect(within(second).queryByRole("button", { name: "Result link" })).toBeNull();
    expect(within(second).getByText(/add one for a link/)).toBeInTheDocument();

    expect(screen.getByText("Every requested sample has been collected.")).toBeInTheDocument();
    const pay = screen.getByRole("region", { name: /Waiting for payment \(1\)/ });
    expect(within(pay).getByText(/₦1,500/)).toBeInTheDocument();
    expect(within(pay).getByRole("link", { name: "OKON, Grace" })).toHaveAttribute(
      "href",
      "/l/starklabs/requests/r3",
    );
  });

  it("says so when the lists can't load", async () => {
    fetchMock.mockResolvedValue(
      json(500, { error: { code: "internal", message: "Something went wrong on our side." } }),
    );
    setup(["front_desk"]);
    expect(await screen.findByText(/Something went wrong/)).toBeInTheDocument();
  });

  it("scientists don't get the front desk lists", () => {
    setup(["lab_scientist"], ["chem_path"]);
    expect(screen.queryByRole("region", { name: /Results ready/ })).toBeNull();
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
