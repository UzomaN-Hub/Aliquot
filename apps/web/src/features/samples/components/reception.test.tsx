// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { Reception } from "./reception";

// The camera reader, faked: it "sees" one label as soon as it starts.
const stop = vi.fn();
vi.mock("@zxing/browser", () => ({
  BrowserMultiFormatReader: class {
    async decodeFromVideoDevice(
      _device: unknown,
      _video: unknown,
      callback: (result: { getText: () => string }, error: unknown, controls: unknown) => void,
    ) {
      const controls = { stop };
      setTimeout(() => callback({ getText: () => "261202-0001-CP1" }, undefined, controls), 0);
      return controls;
    }
  },
}));

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const sample = {
  id: "01936f3e-0000-7000-8000-0000000000c1",
  barcode: "261202-0001-CP1",
  section: "chem_path",
  specimen_name: "Fluoride plasma",
  container: "Fluoride oxalate tube (grey top)",
  status: "collected",
  tests: ["FBS"],
  collected_at: "2026-12-02T09:10:00Z",
  received_at: null,
  rejected_at: null,
  rejection_reason: null,
  due_at: null,
  recollection_of: null,
  recollection: null,
  request: {
    id: "01936f3e-0000-7000-8000-0000000000e1",
    lab_no: "261202-0001",
    priority: "stat",
    created_at: "2026-12-02T09:00:00Z",
    clinical_details: "Polyuria",
  },
  patient: { name: "EZE, Chidinma", sex: "F", date_of_birth: "1990-04-12", dob_estimated: false },
};

function setup(sections: ("chem_path" | "haematology")[] = ["chem_path"]) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Tunde Bello",
        email: "t@x.example",
        roles: ["lab_scientist"],
        sections,
      },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <Reception />
    </QueryClientProvider>,
  );
}

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Reception (decision 035)", () => {
  it("a scan finds the sample; Receive records it and clears the field for the next", async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/receive")) {
        return json(200, {
          ...sample,
          status: "received",
          received_at: "2026-12-02T09:20:00Z",
          due_at: "2026-12-02T10:20:00Z",
        });
      }
      return json(200, sample);
    });
    const user = userEvent.setup();
    setup();

    // A scanner types the code (any case) and presses Enter.
    await user.type(screen.getByLabelText("Barcode"), "261202-0001-cp1{Enter}");

    const found = await screen.findByRole("region", { name: "Sample 261202-0001-CP1" });
    expect(found).toHaveTextContent("EZE, Chidinma");
    expect(found).toHaveTextContent("STAT");
    expect(String(fetchMock.mock.calls[0]?.[0])).toBe("/api/v1/samples/barcode/261202-0001-CP1");

    await user.click(screen.getByRole("button", { name: "Receive sample" }));

    expect(await screen.findByText(/^Received 261202-0001-CP1, due/)).toBeInTheDocument();
    expect(screen.getByLabelText("Barcode")).toHaveValue("");
    expect(screen.getByLabelText("Barcode")).toHaveFocus();
    expect(screen.getByRole("region", { name: "This session" })).toHaveTextContent(
      "261202-0001-CP1Received",
    );
  });

  it("rejecting asks for a reason and names the recollection", async () => {
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/reject")) {
        return json(200, {
          ...sample,
          status: "rejected",
          rejection_reason: "haemolysed",
          recollection: "261202-0001-CP2",
        });
      }
      return json(200, sample);
    });
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText("Barcode"), "261202-0001-CP1{Enter}");
    await user.click(await screen.findByRole("button", { name: "Reject sample" }));

    const dialog = await screen.findByRole("dialog");
    await user.click(screen.getAllByRole("button", { name: "Reject sample" }).at(-1)!);
    expect(dialog).toHaveTextContent("Choose what was wrong with the sample.");

    await user.selectOptions(screen.getByLabelText("Reason"), "haemolysed");
    await user.click(screen.getAllByRole("button", { name: "Reject sample" }).at(-1)!);

    expect(
      await screen.findByText(/Front Desk recollects it as 261202-0001-CP2/),
    ).toBeInTheDocument();
    const call = fetchMock.mock.calls.find(([url]) => String(url).endsWith("/reject"));
    expect(JSON.parse(String(call?.[1]?.body))).toEqual({ reason: "haemolysed" });
  });

  it("another section's sample can't be received here", async () => {
    fetchMock.mockImplementation(async () => json(200, sample));
    const user = userEvent.setup();
    setup(["haematology"]);
    await user.type(screen.getByLabelText("Barcode"), "261202-0001-CP1{Enter}");

    expect(
      await screen.findByText(/belongs to Chemical Pathology. Pass it to that bench/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Receive sample" })).toBeNull();
  });

  it("the camera reads a label and finds the sample, then stops", async () => {
    fetchMock.mockImplementation(async () => json(200, sample));
    const user = userEvent.setup();
    setup();

    await user.click(screen.getByRole("button", { name: "Use camera" }));

    expect(
      await screen.findByRole("region", { name: "Sample 261202-0001-CP1" }),
    ).toBeInTheDocument();
    expect(stop).toHaveBeenCalled();
    expect(screen.queryByRole("region", { name: "Camera scanner" })).toBeNull();
    expect(screen.getByLabelText("Barcode")).toHaveValue("261202-0001-CP1");
  });

  it("says plainly when a scan isn't a sample barcode, or isn't found", async () => {
    fetchMock.mockImplementation(async () =>
      json(404, { code: "sample_not_found", message: "No sample has that barcode in this lab." }),
    );
    const user = userEvent.setup();
    setup();
    await user.type(screen.getByLabelText("Barcode"), "hello{Enter}");
    expect(await screen.findByText(/That isn't a sample barcode/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();

    await user.clear(screen.getByLabelText("Barcode"));
    await user.type(screen.getByLabelText("Barcode"), "261202-0009-CP1{Enter}");
    expect(await screen.findByText("No sample has that barcode in this lab.")).toBeInTheDocument();
  });
});
