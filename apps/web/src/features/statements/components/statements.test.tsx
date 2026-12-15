// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { ReactNode } from "react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { StatementView } from "./statement-view";
import { StatementsPage } from "./statements-page";

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const statement = {
  id: "st1",
  kind: "detailed",
  period_from: "2026-12-01",
  period_to: "2026-12-10",
  sections: ["chem_path"],
  status: "ready",
  requested_by: "Adaeze Nwankwo",
  requested_at: "2026-12-11T08:00:00Z",
  ready_at: "2026-12-11T08:00:05Z",
};
const view = {
  ...statement,
  viewer: "Adaeze Nwankwo",
  viewed_at: "2026-12-11T09:00:00Z",
  data: {
    kind: "detailed",
    period_from: "2026-12-01",
    period_to: "2026-12-10",
    totals: {
      patients: 4,
      requests: 5,
      received: 6,
      rejected: 1,
      released: 5,
      tests_released: 7,
      criticals: 1,
    },
    sections: [
      {
        section: "chem_path",
        name: "Chemical Pathology",
        received: 6,
        rejected: 1,
        released: 5,
        rejections: [{ reason: "Haemolysed", count: 1 }],
        tests: [{ code: "EUCR", count: 4 }],
        median_turnaround_hours: 2.5,
        criticals: [{ parameter: "K", count: 1 }],
        criticals_acknowledged: 1,
      },
    ],
    lines: [
      {
        at: "2026-12-02T09:00:00Z",
        lab_no: "261202-0001",
        barcode: "261202-0001-CP1",
        patient: "ADE, Bola",
        sex: "F",
        age: "36 y",
        section: "Chemical Pathology",
        tests: ["EUCR"],
        clinical_details: "Weakness",
        outcome: "Released",
        criticals: ["K"],
      },
    ],
  },
};

function show(ui: ReactNode) {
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
  return render(<QueryClientProvider client={client}>{ui}</QueryClientProvider>);
}

const posts = (end: string) =>
  fetchMock.mock.calls.filter(
    ([url, init]) => init?.method === "POST" && String(url).endsWith(end),
  );

beforeEach(() => vi.stubGlobal("fetch", fetchMock));
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Lab statements (decision 060)", () => {
  it("asks for the code before making one, then lists it as being made", async () => {
    fetchMock.mockImplementation(async (_url, init) =>
      init?.method === "POST" ? json(200, { ...statement, status: "pending" }) : json(200, []),
    );
    show(<StatementsPage />);
    const user = userEvent.setup();
    const form = await screen.findByRole("form", { name: "Make a statement" });
    await user.click(within(form).getByRole("button", { name: "Make the statement" }));
    expect(await screen.findByText(/6-digit code/, { selector: "p" })).toBeInTheDocument();
    expect(posts("/statements")).toHaveLength(0);

    await user.selectOptions(within(form).getByLabelText("Version"), "detailed");
    await user.type(within(form).getByLabelText("Authenticator code"), "123456");
    await user.click(within(form).getByRole("button", { name: "Make the statement" }));
    await waitFor(() => expect(posts("/statements")).toHaveLength(1));
    const body = JSON.parse(String(posts("/statements")[0]?.[1]?.body));
    expect(body).toMatchObject({ kind: "detailed", code: "123456" });
    expect(body.sections).toEqual(["chem_path", "haematology", "microbiology"]);
  });

  it("reads on screen with a watermark naming the reader", async () => {
    fetchMock.mockResolvedValue(json(200, view));
    show(<StatementView id="st1" />);
    expect(await screen.findByRole("region", { name: "Chemical Pathology" })).toHaveTextContent(
      "median turnaround 2.5 h",
    );
    expect(screen.getByRole("region", { name: "Samples" })).toHaveTextContent("ADE, Bola");
    expect(document.body.textContent).toContain("Adaeze Nwankwo · ");
  });

  it("downloads only with a reason and the code", async () => {
    fetchMock.mockImplementation(async (url) =>
      String(url).endsWith("/download")
        ? new Response("%PDF-1.7", {
            status: 200,
            headers: { "Content-Disposition": 'attachment; filename="stark.pdf"' },
          })
        : json(200, view),
    );
    URL.createObjectURL = vi.fn(() => "blob:x");
    URL.revokeObjectURL = vi.fn();
    show(<StatementView id="st1" />);
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Download as PDF" }));
    const dialog = screen.getByRole("dialog");
    await user.type(within(dialog).getByLabelText("Authenticator code"), "123456");
    await user.click(within(dialog).getByRole("button", { name: "Download PDF" }));
    expect(await within(dialog).findByText(/Say why it's leaving the system/)).toBeInTheDocument();
    expect(posts("/download")).toHaveLength(0);

    await user.type(within(dialog).getByLabelText("Reason"), "Requested by the auditor");
    await user.click(within(dialog).getByRole("button", { name: "Download PDF" }));
    await waitFor(() => expect(posts("/download")).toHaveLength(1));
    expect(JSON.parse(String(posts("/download")[0]?.[1]?.body))).toEqual({
      code: "123456",
      reason: "Requested by the auditor",
    });
  });
});
