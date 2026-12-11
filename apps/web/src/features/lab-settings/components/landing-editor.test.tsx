// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { LandingEditor } from "./landing-editor";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const landing = {
  slug: "starklabs",
  template: "classic",
  statement: null,
  about: null,
  mission: null,
  vision: null,
  background_version: null,
};

function setup() {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Adaeze Nwankwo",
        email: "a@x.example",
        roles: ["manager"],
        sections: [],
      },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <LandingEditor />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Landing page editor (decision 055)", () => {
  it("saves the layout and words, and links to the page in a new tab", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "PUT"
        ? json(200, { ...landing, ...JSON.parse(String(init.body)) })
        : json(200, landing),
    );
    setup();
    const user = userEvent.setup();

    expect(await screen.findByRole("heading", { name: "Landing page" })).toBeInTheDocument();
    const view = screen.getByRole("link", { name: /View the page/ });
    expect(view).toHaveAttribute("href", "/l/starklabs");
    expect(view).toHaveAttribute("target", "_blank"); // staff stay in the app
    expect(screen.getByText("No picture yet.")).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Layout"), "split");
    await user.type(screen.getByLabelText("Statement"), "Accurate results, on time.");
    await user.click(screen.getByRole("button", { name: "Save landing page" }));

    expect(
      await screen.findByText(/Saved\. Your page shows it within 5 minutes/),
    ).toBeInTheDocument();
    const put = fetchMock.mock.calls.find(([, init]) => init?.method === "PUT");
    expect(JSON.parse(String(put?.[1]?.body))).toMatchObject({
      template: "split",
      statement: "Accurate results, on time.",
      about: "",
    });
  });

  it("says what's too long before sending", async () => {
    fetchMock.mockResolvedValue(json(200, landing));
    setup();
    const user = userEvent.setup();
    await screen.findByRole("heading", { name: "Landing page" });
    await user.click(screen.getByLabelText("Statement"));
    await user.paste("x".repeat(161));
    await user.click(screen.getByRole("button", { name: "Save landing page" }));
    expect(await screen.findByText("Keep the statement to 160 characters.")).toBeInTheDocument();
    expect(fetchMock.mock.calls.some(([, init]) => init?.method === "PUT")).toBe(false);
  });

  it("shows when the page can't be loaded", async () => {
    fetchMock.mockResolvedValue(
      json(500, { error: { code: "internal", message: "Something went wrong on our side." } }),
    );
    setup();
    expect(await screen.findByText(/Something went wrong/)).toBeInTheDocument();
  });
});
