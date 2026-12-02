// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { PatientSearch } from "./patient-search";
import { RegisterPatient } from "./register-patient";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push, replace: vi.fn() }),
}));

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const patient = {
  id: "01936f3e-0000-7000-8000-0000000000c1",
  hospital_no: "TVN-0001",
  surname: "Eze",
  other_names: "Chidinma Grace",
  sex: "F",
  date_of_birth: "1990-04-12",
  dob_estimated: false,
  phone: "2348031234567",
  email: null,
  address: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};

function setup(ui: ReactNode) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Blessing Okon",
        email: "b@x.example",
        roles: ["front_desk"],
        sections: [],
      },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  push.mockReset();
});

describe("PatientSearch", () => {
  it("shows recent patients, then searches with the text in the body, never the URL", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/recent") ? json(200, []) : json(200, [patient]),
    );
    setup(<PatientSearch />);
    expect(await screen.findByText("No patients yet.")).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText("Find a patient"), "ezeh");

    const link = await screen.findByRole("link", { name: "EZE, Chidinma Grace" });
    expect(link).toHaveAttribute("href", `/l/tavnit/patients/${patient.id}`);
    const row = link.closest("tr")!;
    expect(within(row).getByText("0803 123 4567")).toBeInTheDocument();
    const search = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/search"))!;
    expect(String(search[0])).toBe("/api/v1/patients/search"); // nothing in the URL
    expect(JSON.parse(String(search[1]?.body))).toEqual({ query: "ezeh" });
  });

  it("no match: says what to try and offers to register", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/recent") ? json(200, []) : json(200, []),
    );
    setup(<PatientSearch />);
    await userEvent.type(screen.getByLabelText("Find a patient"), "zzqx");
    expect(await screen.findByText(/No patient matches/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Register a new patient" })).toBeInTheDocument();
  });
});

describe("RegisterPatient", () => {
  async function fill() {
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Surname"), "Eze");
    await user.type(screen.getByLabelText("Other names"), "Chidinma Grace");
    await user.selectOptions(screen.getByLabelText("Sex"), "F");
    await user.type(screen.getByLabelText("Date of birth"), "1990-04-12");
    return user;
  }

  it("needs sex and a birth date (or an age)", async () => {
    setup(<RegisterPatient />);
    await userEvent.click(screen.getByRole("button", { name: "Register patient" }));
    expect(await screen.findByText("Choose the sex.")).toBeInTheDocument();
    expect(screen.getByText(/Enter the date of birth, or tick/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("a possible duplicate shows the match; registering anyway confirms it", async () => {
    let attempts = 0;
    fetchMock.mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.endsWith("/duplicates")) return json(200, [patient]);
      attempts += 1;
      const body = JSON.parse(String(init?.body));
      if (!body.confirm_new) {
        return json(409, {
          code: "possible_duplicate",
          message: "This may be a patient you already have.",
        });
      }
      return json(200, { ...patient, id: "01936f3e-0000-7000-8000-0000000000c2" });
    });
    setup(<RegisterPatient />);
    const user = await fill();
    await user.click(screen.getByRole("button", { name: "Register patient" }));

    expect(
      await screen.findByRole("heading", { name: "Is this someone you already have?" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "EZE, Chidinma Grace" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /different person: register them/ }));
    await waitFor(() =>
      expect(push).toHaveBeenCalledWith("/l/tavnit/patients/01936f3e-0000-7000-8000-0000000000c2"),
    );
    expect(attempts).toBe(2);
  });

  it("only the age known: sends the age, not a birth date", async () => {
    fetchMock.mockResolvedValue(json(200, patient));
    setup(<RegisterPatient />);
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Surname"), "Bello");
    await user.type(screen.getByLabelText("Other names"), "Musa");
    await user.selectOptions(screen.getByLabelText("Sex"), "M");
    await user.click(screen.getByLabelText(/Only the age is known/));
    await user.type(screen.getByLabelText("Age"), "45");
    await user.click(screen.getByRole("button", { name: "Register patient" }));

    await waitFor(() => expect(push).toHaveBeenCalled());
    const body = JSON.parse(String(fetchMock.mock.calls[0]![1]?.body));
    expect(body).toMatchObject({ age_value: 45, age_unit: "years", confirm_new: false });
    expect(body).not.toHaveProperty("date_of_birth");
  });
});
