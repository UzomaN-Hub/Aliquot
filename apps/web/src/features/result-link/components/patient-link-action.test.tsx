// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { PatientLinkAction } from "./patient-link-action";

const fetchMock = vi.fn<typeof fetch>();
const json = (body: unknown) =>
  new Response(JSON.stringify(body), {
    status: 200,
    headers: { "Content-Type": "application/json" },
  });

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  useSessionStore.setState({
    session: {
      accessToken: "token",
      expiresAt: Date.now() + 10 * 60_000,
      user: {
        id: "u1",
        fullName: "Grace Etim",
        email: "g@x.example",
        roles: ["front_desk"],
        sections: [],
      },
      lab: { name: "Stark Labs", slug: "starklabs", timezone: "Africa/Lagos" },
    },
  });
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
});

describe("Send by WhatsApp (decision 061)", () => {
  it("opens the lab's own WhatsApp with the patient's number and the message", async () => {
    fetchMock.mockResolvedValue(
      json({
        url: "https://app.example/r#tok",
        expires_at: "2026-12-17T10:00:00Z",
        phone: "2348031234567",
        message: "Hello Ada, your results from Stark Labs are ready: https://app.example/r#tok",
      }),
    );
    render(
      <PatientLinkAction
        lab="starklabs"
        sampleId="s1"
        barcode="261215-0001-CP1"
        timezone="Africa/Lagos"
      />,
    );
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Result link" }));
    await user.click(screen.getByRole("button", { name: "Make the link" }));
    const send = await screen.findByRole("link", { name: "Send by WhatsApp" });
    expect(send).toHaveAttribute("target", "_blank"); // Aliquot stays open
    expect(send.getAttribute("href")).toMatch(/^https:\/\/wa\.me\/2348031234567\?text=Hello%20Ada/);
  });
});
