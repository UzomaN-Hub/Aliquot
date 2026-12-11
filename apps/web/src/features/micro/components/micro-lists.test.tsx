// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import type { Role } from "@/features/auth/schemas";
import { useSessionStore } from "@/stores/session";

import { MicroListsPage } from "./micro-lists";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const lists = {
  organisms: [
    { id: "o1", name: "Escherichia coli", gram: "neg", active: true },
    { id: "o2", name: "Proteus vulgaris", gram: "neg", active: false },
  ],
  antibiotics: [
    { id: "a1", name: "Ceftriaxone", drug_class: "Cephalosporins", active: true },
    { id: "a2", name: "Gentamicin", drug_class: "Aminoglycosides", active: true },
  ],
  panels: [{ id: "p1", name: "Urine, Gram-negative", active: true, antibiotic_ids: ["a2", "a1"] }],
};
const empty = { organisms: [], antibiotics: [], panels: [] };

function setup(roles: Role[] = ["manager"]) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: { id: "u1", fullName: "Adaeze Nwankwo", email: "a@x.example", roles, sections: [] },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <MicroListsPage />
    </QueryClientProvider>,
  );
}

const calls = (method: string) =>
  fetchMock.mock.calls.filter(([, init]) => (init?.method ?? "GET") === method);

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Organisms and antibiotics (decision 056)", () => {
  it("a new lab starts from the defaults", async () => {
    fetchMock.mockImplementation(async (url) =>
      String(url).endsWith("/defaults")
        ? json(200, { organisms: 26, antibiotics: 30, panels: 4 })
        : json(200, empty),
    );
    setup();
    await userEvent.click(await screen.findByRole("button", { name: "Load the default lists" }));
    await waitFor(() => expect(calls("POST")).toHaveLength(1));
    expect(String(calls("POST")[0]?.[0])).toContain("/micro/lists/defaults");
  });

  it("scientists read the lists but change nothing", async () => {
    fetchMock.mockResolvedValue(json(200, lists));
    setup(["chief_scientist"]);
    expect(await screen.findByText("Escherichia coli")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Retire" })).toBeNull();
    expect(screen.queryByRole("button", { name: "Add organism" })).toBeNull();
  });

  it("shows retired entries, panels in bench order, and retires an organism", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "PATCH"
        ? json(200, { ...lists.organisms[0], active: false })
        : json(200, lists),
    );
    setup();
    expect(await screen.findByText(/\(retired\)/)).toBeInTheDocument();
    const panel = screen.getByRole("listitem", { name: "Urine, Gram-negative" });
    expect(within(panel).getByText("Gentamicin, Ceftriaxone")).toBeInTheDocument();

    const row = screen.getByText("Escherichia coli").closest("tr")!;
    await userEvent.click(within(row).getByRole("button", { name: "Retire" }));
    await waitFor(() => expect(calls("PATCH")).toHaveLength(1));
    expect(JSON.parse(String(calls("PATCH")[0]?.[1]?.body))).toEqual({ active: false });
  });

  it("a new panel keeps the order antibiotics were ticked", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "POST"
        ? json(200, { id: "p2", name: "Mine", active: true, antibiotic_ids: ["a1", "a2"] })
        : json(200, lists),
    );
    setup();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Add a panel" }));
    const form = screen.getByRole("form", { name: "New panel" });
    await user.type(within(form).getByLabelText(/Panel name/), "Mine");
    await user.click(within(form).getByLabelText(/Ceftriaxone/));
    await user.click(within(form).getByLabelText(/Gentamicin/));
    await user.click(within(form).getByRole("button", { name: "Save panel" }));
    await waitFor(() => expect(calls("POST")).toHaveLength(1));
    expect(JSON.parse(String(calls("POST")[0]?.[1]?.body))).toEqual({
      name: "Mine",
      antibiotic_ids: ["a1", "a2"],
      active: true,
    });
  });

  it("a duplicate name says so", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "POST"
        ? json(409, {
            code: "name_taken",
            message: "This lab already has an organism with that name.",
          })
        : json(200, lists),
    );
    setup();
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("New organism"), "escherichia coli");
    await user.click(screen.getByRole("button", { name: "Add organism" }));
    expect(await screen.findByText(/already has an organism/)).toBeInTheDocument();
  });
});
