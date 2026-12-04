// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { WorklistPage } from "./worklist";

const replace = vi.fn();
let search = new URLSearchParams();
vi.mock("next/navigation", () => ({
  useSearchParams: () => search,
  useRouter: () => ({ replace, push: vi.fn() }),
  usePathname: () => "/l/tavnit/worklist",
}));

/** A stand-in for the browser's EventSource that the test drives by hand. */
class FakeEventSource {
  static last: FakeEventSource | null = null;
  url: string;
  onerror: (() => void) | null = null;
  closed = false;
  private listeners = new Map<string, ((event: MessageEvent<string>) => void)[]>();
  constructor(url: string) {
    this.url = url;
    FakeEventSource.last = this;
  }
  addEventListener(type: string, listener: (event: MessageEvent<string>) => void) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }
  emit(type: string, data: unknown) {
    for (const listener of this.listeners.get(type) ?? []) {
      listener(new MessageEvent(type, { data: JSON.stringify(data) }));
    }
  }
  close() {
    this.closed = true;
  }
}

const fetchMock = vi.fn<typeof fetch>();
const json = (status: number, body: unknown) =>
  new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });

const item = (barcode: string, name: string, extra: Record<string, unknown> = {}) => ({
  id: `01936f3e-0000-7000-8000-00000000${barcode.slice(7, 11)}`, // the day's number: hex digits
  barcode,
  status: "received",
  is_stat: false,
  specimen_name: "Fluoride plasma",
  tests: ["FBS"],
  received_at: "2026-12-04T09:00:00Z",
  due_at: "2999-12-04T10:00:00Z",
  lab_no: barcode.slice(0, 11),
  patient_name: name,
  sex: "F",
  date_of_birth: "1990-04-12",
  dob_estimated: false,
  ...extra,
});

function setup(sections: ("chem_path" | "haematology")[] = ["chem_path"]) {
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Chidinma Eze",
        email: "c@x.example",
        roles: ["lab_scientist"],
        sections,
      },
      lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
    },
  });
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(
    <QueryClientProvider client={client}>
      <WorklistPage />
    </QueryClientProvider>,
  );
}

beforeEach(() => {
  search = new URLSearchParams();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("EventSource", FakeEventSource);
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  replace.mockReset();
  FakeEventSource.last = null;
});

describe("Worklist (decision 036)", () => {
  it("a sample received elsewhere appears at once, without a refresh", async () => {
    let items = [item("261204-0001-CP1", "EZE, Ada")];
    fetchMock.mockImplementation(async (input) => {
      const url = String(input);
      if (url.endsWith("/realtime/ticket")) {
        return json(200, {
          stream_url: "http://127.0.0.1:8000/v1/realtime/stream?ticket=abc",
          expires_in: 60,
        });
      }
      return json(200, { section: "chem_path", items, truncated: false });
    });
    setup();

    expect(await screen.findByRole("row", { name: "Sample 261204-0001-CP1" })).toBeInTheDocument();
    const stream = FakeEventSource.last!;
    expect(stream.url).toContain("/v1/realtime/stream?ticket=abc");
    act(() => stream.emit("ready", { sections: ["chem_path"] }));
    expect(await screen.findByText(/Live: new samples appear/)).toBeInTheDocument();

    // Reception receives a STAT sample on another computer.
    items = [item("261204-0002-CP1", "OBI, Musa", { is_stat: true }), ...items];
    act(() =>
      stream.emit("change", {
        type: "sample.received",
        section: "chem_path",
        sample_id: "x",
      }),
    );

    const stat = await screen.findByRole("row", { name: "Sample 261204-0002-CP1" });
    expect(stat).toHaveTextContent("STAT");
    const rows = screen.getAllByRole("row").slice(1); // after the header
    expect(rows[0]).toHaveTextContent("OBI, Musa"); // STAT first
  });

  it("without live updates it says so and keeps refreshing", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/realtime/ticket")
        ? json(503, { code: "live_updates_off", message: "Live updates are off." })
        : json(200, {
            section: "chem_path",
            items: [item("261204-0001-CP1", "EZE, Ada", { due_at: "2020-01-01T00:00:00Z" })],
            truncated: false,
          }),
    );
    setup();

    expect(await screen.findByText(/refreshes every 30 seconds/)).toBeInTheDocument();
    const row = await screen.findByRole("row", { name: "Sample 261204-0001-CP1" });
    expect(row).toHaveTextContent("Overdue"); // in words, not colour alone
  });

  it("search narrows the rows but the count stays real; clearing brings them back", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/realtime/ticket")
        ? json(503, { code: "live_updates_off", message: "off" })
        : json(200, {
            section: "chem_path",
            items: [item("261204-0001-CP1", "EZE, Ada"), item("261204-0002-CP1", "OBI, Musa")],
            truncated: false,
          }),
    );
    const user = userEvent.setup();
    setup();
    expect(await screen.findByRole("heading", { name: "2 waiting" })).toBeInTheDocument();

    await user.type(screen.getByRole("searchbox", { name: "Search lab no. or patient" }), "obi");
    expect(screen.getAllByRole("row")).toHaveLength(2); // header + Musa
    expect(screen.getByRole("row", { name: "Sample 261204-0002-CP1" })).toBeInTheDocument();

    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "Okafor");
    expect(screen.getByText("No samples match “Okafor”.")).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "2 waiting" })).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Clear search" }));
    expect(screen.getAllByRole("row")).toHaveLength(3);
  });

  it("an empty bench says what will appear", async () => {
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/realtime/ticket")
        ? json(503, { code: "live_updates_off", message: "off" })
        : json(200, { section: "chem_path", items: [], truncated: false }),
    );
    setup();
    expect(await screen.findByText(/Worklist clear/)).toBeInTheDocument();
  });

  it("someone in two sections can switch, and the URL keeps it", async () => {
    search = new URLSearchParams("section=haematology");
    fetchMock.mockImplementation(async (input) =>
      String(input).endsWith("/realtime/ticket")
        ? json(503, { code: "live_updates_off", message: "off" })
        : json(200, { section: "haematology", items: [], truncated: false }),
    );
    setup(["chem_path", "haematology"]);

    expect(await screen.findByText("Haematology", { selector: "p" })).toBeInTheDocument();
    expect(
      fetchMock.mock.calls.some(([url]) => String(url).endsWith("worklist?section=haematology")),
    ).toBe(true);
  });
});
