// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { NewRequest } from "./new-request";
import { RequestDetail } from "./request-detail";

const push = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ push, replace: vi.fn() }),
}));

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const PATIENT = "01936f3e-0000-7000-8000-0000000000d1";
const patient = {
  id: PATIENT,
  hospital_no: null,
  surname: "Eze",
  other_names: "Chidinma",
  sex: "F",
  date_of_birth: "1990-04-12",
  dob_estimated: false,
  phone: null,
  email: null,
  address: null,
  created_at: "2026-12-01T10:00:00Z",
  updated_at: "2026-12-01T10:00:00Z",
};
const test = (code: string, name: string, price: number | null, id: string) => ({
  id,
  section: "chem_path",
  code,
  name,
  specimen: "Serum",
  price_kobo: price,
  tat_minutes: 60,
  active: true,
  parameter_count: 1,
});
const FBS = test(
  "FBS",
  "Fasting blood sugar (FBS)",
  150000,
  "01936f3e-0000-7000-8000-0000000000a1",
);
const EUCR = test("EUCR", "E/U/Cr", 600000, "01936f3e-0000-7000-8000-0000000000a2");
const LFT = test("LFT", "Liver function tests (LFT)", null, "01936f3e-0000-7000-8000-0000000000a3");
const request = {
  id: "01936f3e-0000-7000-8000-0000000000e1",
  lab_no: "261202-0001",
  patient_id: PATIENT,
  doctor: null,
  priority: "stat",
  clinical_details: null,
  amount_kobo: 750000,
  payment_status: "awaiting",
  payment_method: null,
  paid_at: null,
  pay_later_reason: null,
  created_at: "2026-12-02T09:00:00Z",
  items: [
    { test_id: FBS.id, code: "FBS", name: FBS.name, section: "chem_path", price_kobo: 150000 },
    { test_id: EUCR.id, code: "EUCR", name: "E/U/Cr", section: "chem_path", price_kobo: 600000 },
  ],
  containers: [
    {
      id: "01936f3e-0000-7000-8000-0000000000c1",
      barcode: "261202-0001-CP1",
      section: "chem_path",
      specimen_name: "Fluoride plasma",
      container: "Fluoride oxalate tube (grey top)",
      status: "awaiting_collection",
      tests: ["FBS"],
      collected_at: null,
      rejection_reason: null,
    },
    {
      id: "01936f3e-0000-7000-8000-0000000000c2",
      barcode: "261202-0001-CP2",
      section: "chem_path",
      specimen_name: "Serum",
      container: "Plain or gel tube (red or yellow top)",
      status: "awaiting_collection",
      tests: ["EUCR"],
      collected_at: null,
      rejection_reason: null,
    },
  ],
};

function setup(ui: ReactNode, roles: ("front_desk" | "manager")[] = ["front_desk"]) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: { id: "u1", fullName: "Blessing Okon", email: "b@x.example", roles, sections: [] },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

function lastBody(url: string) {
  const call = [...fetchMock.mock.calls].reverse().find(([u]) => String(u) === url);
  return JSON.parse(String(call?.[1]?.body));
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  push.mockReset();
});

describe("NewRequest", () => {
  it("totals the chosen tests, blocks unpriced ones, sends STAT and the doctor", async () => {
    const doctor = {
      id: "01936f3e-0000-7000-8000-0000000000f1",
      name: "Dr Musa Bello",
      phone: null,
      facility: "Ikeja General",
      ward_or_clinic: null,
    };
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/catalogue/tests")) return json(200, [FBS, EUCR, LFT]);
      if (url.endsWith("/doctors/search")) return json(200, [doctor]);
      if (url.endsWith("/requests")) return json(200, request);
      return json(200, patient);
    });
    const user = userEvent.setup();
    setup(<NewRequest patientId={PATIENT} />);

    const lft = await screen.findByLabelText(/Liver function tests/);
    expect(lft).toBeDisabled(); // no price yet
    expect(screen.getByText(/No price yet: ask your lab manager/)).toBeInTheDocument();

    await user.click(screen.getByLabelText(/Fasting blood sugar/));
    await user.click(screen.getByLabelText(/E\/U\/Cr/));
    expect(screen.getByText("₦7,500")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Dr Musa Bello/ }));
    await user.click(screen.getByLabelText(/STAT/));
    await user.type(screen.getByLabelText(/Clinical details/), "Known diabetic");
    await user.click(screen.getByRole("button", { name: "Create request" }));

    await waitFor(() => expect(push).toHaveBeenCalledWith(`/l/tavnit/requests/${request.id}`));
    expect(lastBody("/api/v1/requests")).toEqual({
      patient_id: PATIENT,
      doctor_id: doctor.id,
      priority: "stat",
      clinical_details: "Known diabetic",
      test_ids: [FBS.id, EUCR.id],
    });
  });

  it("asks for a test before creating", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/catalogue/tests")
        ? json(200, [FBS])
        : String(input).endsWith("/doctors/search")
          ? json(200, [])
          : json(200, patient),
    );
    setup(<NewRequest patientId={PATIENT} />);
    await userEvent.click(await screen.findByRole("button", { name: "Create request" }));
    expect(await screen.findByText("Choose at least one test.")).toBeInTheDocument();
  });
});

describe("RequestDetail", () => {
  it("front desk records payment of the request's own total", async () => {
    // A fake server that remembers the payment, as the real one does: the page reloads
    // the request after paying and must then see it paid.
    let current: Record<string, unknown> = request;
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/payment")) {
        current = {
          ...request,
          payment_status: "paid",
          payment_method: "pos",
          paid_at: "2026-12-02T09:05:00Z",
        };
        return json(200, current);
      }
      if (url.includes("/patients/")) return json(200, patient);
      return json(200, current);
    });
    const user = userEvent.setup();
    setup(<RequestDetail id={request.id} />);

    expect(await screen.findByText("261202-0001")).toBeInTheDocument();
    expect(screen.getByText(/STAT: urgent/)).toBeInTheDocument();
    expect(screen.getByText(/Awaiting payment: ₦7,500/)).toBeInTheDocument();

    await user.selectOptions(screen.getByLabelText("Paid by"), "pos");
    await user.click(screen.getByRole("button", { name: "Record payment of ₦7,500" }));

    expect(await screen.findByText(/Paid ₦7,500 by POS/)).toBeInTheDocument();
    // Once paid, the labels can be printed.
    expect(screen.getByRole("link", { name: "Print labels" })).toHaveAttribute(
      "href",
      `/l/tavnit/requests/${request.id}/labels`,
    );
    expect(screen.getByText("261202-0001-CP1")).toBeInTheDocument();
    expect(lastBody(`/api/v1/requests/${request.id}/payment`)).toEqual({
      method: "pos",
      amount_kobo: 750000,
    });
  });

  it("front desk marks a container collected once the request is paid", async () => {
    let current: Record<string, unknown> = {
      ...request,
      payment_status: "paid",
      payment_method: "cash",
    };
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/collect")) {
        const first = { ...request.containers[0], status: "collected" } as Record<string, unknown>;
        first.collected_at = "2026-12-02T09:10:00Z";
        current = { ...current, containers: [first, request.containers[1]] };
        return json(200, {
          ...first,
          status: "collected",
          collected_at: "2026-12-02T09:10:00Z",
          received_at: null,
          rejected_at: null,
          due_at: null,
          recollection_of: null,
          recollection: null,
          request: {
            id: request.id,
            lab_no: request.lab_no,
            priority: "stat",
            created_at: request.created_at,
            clinical_details: null,
          },
          patient: {
            name: "EZE, Chidinma",
            sex: "F",
            date_of_birth: "1990-04-12",
            dob_estimated: false,
          },
        });
      }
      if (url.includes("/patients/")) return json(200, patient);
      return json(200, current);
    });
    const user = userEvent.setup();
    setup(<RequestDetail id={request.id} />);

    const first = await screen.findByRole("listitem", { name: "Container 261202-0001-CP1" });
    await user.click(within(first).getByRole("button", { name: "Mark collected" }));

    expect(await within(first).findByText(/^Collected 2 Dec 2026/)).toBeInTheDocument();
    const second = screen.getByRole("listitem", { name: "Container 261202-0001-CP2" });
    expect(within(second).getByRole("button", { name: "Mark collected" })).toBeInTheDocument();
  });

  it("nobody can mark a container collected before payment", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).includes("/patients/") ? json(200, patient) : json(200, request),
    );
    setup(<RequestDetail id={request.id} />);
    const first = await screen.findByRole("listitem", { name: "Container 261202-0001-CP1" });
    expect(within(first).queryByRole("button", { name: "Mark collected" })).toBeNull();
    expect(within(first).getByText("Awaiting collection")).toBeInTheDocument();
  });

  it("a Manager can allow pay later; front desk can't", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).includes("/patients/") ? json(200, patient) : json(200, request),
    );
    setup(<RequestDetail id={request.id} />, ["manager"]);
    expect(await screen.findByRole("button", { name: "Allow pay later" })).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Record payment/ })).toBeNull();
  });
});
