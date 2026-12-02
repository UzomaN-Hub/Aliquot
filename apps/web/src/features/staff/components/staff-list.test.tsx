// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { StaffList } from "./staff-list";

const fetchMock = vi.fn<typeof fetch>();

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const ME = "01936f3e-0000-7000-8000-000000000001";
const person = (over: Record<string, unknown>) => ({
  id: "01936f3e-0000-7000-8000-000000000002",
  full_name: "Tunde Bakare",
  email: "tunde@tavnit-labs.example",
  roles: ["lab_scientist"],
  sections: ["chem_path"],
  status: "active",
  two_factor: false,
  last_login_at: null,
  created_at: "2026-12-01T10:00:00Z",
  ...over,
});
const me = person({
  id: ME,
  full_name: "Ifeoma Adeyemi",
  email: "ifeoma@tavnit-labs.example",
  roles: ["manager"],
  sections: [],
  two_factor: true,
});

function renderList(ui: ReactNode = <StaffList />) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

/** Answers by URL, so the list and the sections can load in any order. */
function routes(map: Record<string, () => Response>) {
  fetchMock.mockImplementation(async (input, init) => {
    const url = String(input);
    const method = init?.method ?? "GET";
    const handler = map[`${method} ${url}`];
    if (!handler) throw new Error(`Unexpected ${method} ${url}`);
    return handler();
  });
}

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: ME,
        fullName: "Ifeoma Adeyemi",
        email: "ifeoma@tavnit-labs.example",
        roles: ["manager"],
        sections: [],
      },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("StaffList", () => {
  it("lists people with roles, sections, status and 2FA; marks you", async () => {
    routes({
      "GET /api/v1/staff": () => json(200, [me, person({})]),
      "GET /api/v1/staff/sections": () => json(200, ["chem_path", "haematology"]),
    });
    renderList();

    const row = (await screen.findByRole("link", { name: "Tunde Bakare" })).closest("tr")!;
    expect(within(row).getByText("Lab Scientist")).toBeInTheDocument();
    expect(within(row).getByText("Chemical Pathology")).toBeInTheDocument();
    expect(within(row).getByText("Not yet")).toBeInTheDocument();
    expect(screen.getByText("(you)")).toBeInTheDocument();
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("2 people");
    const [, init] = fetchMock.mock.calls[0]!;
    expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer token");
  });

  it("only you: says so and offers to invite", async () => {
    routes({ "GET /api/v1/staff": () => json(200, [me]) });
    renderList();
    expect(await screen.findByText(/Just you so far/)).toBeInTheDocument();
  });

  it("someone who isn't a Manager is told plainly", async () => {
    routes({
      "GET /api/v1/staff": () =>
        json(403, { code: "not_allowed", message: "Only a lab Manager can do this." }),
    });
    renderList();
    expect(
      await screen.findByRole("heading", { name: "Only a lab Manager can manage staff." }),
    ).toBeInTheDocument();
  });

  it("a failed load offers to try again", async () => {
    routes({ "GET /api/v1/staff": () => json(500, { code: "server_error", message: "Oops." }) });
    renderList();
    expect(await screen.findByRole("button", { name: "Try again" })).toBeInTheDocument();
  });

  it("invite: sections appear for scientists only, then the link is shown once", async () => {
    let body: unknown = null;
    let key: string | null = null;
    routes({
      "GET /api/v1/staff": () => json(200, [me]),
      "GET /api/v1/staff/sections": () => json(200, ["chem_path", "haematology"]),
    });
    const user = userEvent.setup();
    renderList();

    await user.click(await screen.findByRole("button", { name: "Invite staff" }));
    const dialog = await screen.findByRole("dialog");
    await user.type(within(dialog).getByLabelText("Full name"), "Amina Yusuf");
    await user.type(within(dialog).getByLabelText("Work email"), "amina@tavnit-labs.example");

    await user.click(within(dialog).getByLabelText(/Front Desk/));
    expect(within(dialog).queryByText("Sections")).not.toBeInTheDocument();
    await user.click(within(dialog).getByLabelText(/Front Desk/));

    await user.click(within(dialog).getByLabelText(/Chief Scientist/));
    await user.click(within(dialog).getByRole("button", { name: "Create invite link" }));
    expect(
      await within(dialog).findByText(
        "Chief Scientists and Lab Scientists need at least one section.",
      ),
    ).toBeInTheDocument();

    await user.click(within(dialog).getByLabelText("Haematology"));
    fetchMock.mockImplementation(async (input, init) => {
      if (String(input) === "/api/v1/staff" && init?.method === "POST") {
        body = JSON.parse(String(init.body));
        key = new Headers(init.headers).get("Idempotency-Key");
        return json(200, {
          member: person({ full_name: "Amina Yusuf", status: "invited" }),
          invite_url: "http://localhost:3000/l/tavnit/set-password#token=abc",
        });
      }
      if (String(input) === "/api/v1/staff/sections")
        return json(200, ["chem_path", "haematology"]);
      return json(200, [me]);
    });
    await user.click(within(dialog).getByRole("button", { name: "Create invite link" }));

    expect(await screen.findByRole("heading", { name: "Amina is invited" })).toBeInTheDocument();
    expect(screen.getByText(/set-password#token=abc/)).toBeInTheDocument();
    expect(body).toEqual({
      full_name: "Amina Yusuf",
      email: "amina@tavnit-labs.example",
      roles: ["chief_scientist"],
      sections: ["haematology"],
    });
    expect(key).toMatch(/^[0-9a-f-]{36}$/);
  });
});
