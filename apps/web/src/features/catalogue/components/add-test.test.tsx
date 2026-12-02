// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { AddTest } from "./add-test";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push, replace: vi.fn() }),
}));

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const created = {
  id: "01936f3e-0000-7000-8000-0000000000b1",
  section: "haematology",
  code: "BGRP",
  name: "Blood group and Hb",
  specimen: "Whole blood",
  container: "EDTA (purple top)",
  price_kobo: 300000,
  tat_minutes: 60,
  active: true,
  parameter_count: 2,
  parameters: [],
};

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Ifeoma",
        email: "i@x.example",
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
  push.mockReset();
});

describe("AddTest (decision 032)", () => {
  it("sends a new specimen, a number field and a choice field", async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/staff/sections")) return json(200, ["chem_path", "haematology"]);
      if (url.endsWith("/catalogue/specimens")) return json(200, []);
      return json(200, created);
    });
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <AddTest />
      </QueryClientProvider>,
    );

    await screen.findByRole("option", { name: "Haematology" });
    await user.selectOptions(screen.getByLabelText("Section"), "haematology");
    await user.type(screen.getAllByLabelText(/^Code/)[0]!, "bgrp");
    await user.type(screen.getAllByLabelText("Name")[0]!, "Blood group and Hb");
    await user.selectOptions(screen.getByLabelText("Specimen"), "new");
    await user.type(await screen.findByLabelText(/Specimen name/), "Whole blood");
    await user.type(screen.getByLabelText(/Container/), "EDTA (purple top)");
    await user.type(screen.getByLabelText(/Turnaround/), "60");
    await user.type(screen.getByLabelText(/Price/), "3000");

    // Field 1: Haemoglobin, a number.
    await user.type(screen.getAllByLabelText(/^Code/)[1]!, "HB");
    await user.type(screen.getAllByLabelText("Name")[1]!, "Haemoglobin");
    await user.type(screen.getByLabelText(/^Unit/), "g/dL");
    await user.clear(screen.getByLabelText("Decimal places"));
    await user.type(screen.getByLabelText("Decimal places"), "1");

    // Field 2: blood group, one of a list.
    await user.click(screen.getByRole("button", { name: "Add another result field" }));
    await user.type(screen.getAllByLabelText(/^Code/)[2]!, "ABO");
    await user.type(screen.getAllByLabelText("Name")[2]!, "Blood group");
    await user.selectOptions(screen.getAllByLabelText("Result is")[1]!, "choice");
    await user.type(await screen.findByLabelText(/Answers/), "A+, B+, AB+, O+");

    await user.click(screen.getByRole("button", { name: "Add test" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith(`/l/tavnit/catalogue/${created.id}`));
    const call = fetchMock.mock.calls.find(([, init]) => init?.method === "POST")!;
    expect(JSON.parse(String(call[1]?.body))).toEqual({
      section: "haematology",
      code: "bgrp",
      name: "Blood group and Hb",
      tat_minutes: 60,
      price_kobo: 300000,
      new_specimen: { name: "Whole blood", container: "EDTA (purple top)" },
      parameters: [
        { code: "HB", name: "Haemoglobin", value_type: "numeric", decimals: 1, unit: "g/dL" },
        {
          code: "ABO",
          name: "Blood group",
          value_type: "choice",
          choices: ["A+", "B+", "AB+", "O+"],
        },
      ],
    });
  }, 20_000); // lots of typing: slow under a full parallel run

  it("a choice field needs at least two answers", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/staff/sections") ? json(200, ["haematology"]) : json(200, []),
    );
    const user = userEvent.setup();
    render(
      <QueryClientProvider
        client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
      >
        <AddTest />
      </QueryClientProvider>,
    );
    await user.selectOptions(await screen.findByLabelText("Result is"), "choice");
    await user.type(await screen.findByLabelText(/Answers/), "only one");
    await user.click(screen.getByRole("button", { name: "Add test" }));
    expect(await screen.findByText(/at least two different answers/)).toBeInTheDocument();
  });
});
