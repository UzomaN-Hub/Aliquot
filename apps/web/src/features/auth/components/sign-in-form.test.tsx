// @vitest-environment jsdom
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { useSessionStore } from "@/stores/session";

import { SignInForm } from "./sign-in-form";

const replace = vi.fn();
vi.mock("next/navigation", () => ({
  useSearchParams: () => new URLSearchParams(),
  useRouter: () => ({ replace }),
}));

const fetchMock = vi.fn<typeof fetch>();

function json(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

const session = {
  access_token: "token",
  token_type: "bearer",
  expires_in: 900,
  user: {
    id: "01936f3e-0000-7000-8000-000000000001",
    full_name: "Ifeoma Adeyemi",
    email: "ifeoma@tavnit-labs.example",
    roles: ["manager"],
    sections: [],
  },
  lab: { name: "Tavnit Labs", slug: "tavnit", timezone: "Africa/Lagos" },
};

beforeEach(() => {
  vi.stubGlobal("fetch", fetchMock);
  useSessionStore.setState({ session: null });
});
afterEach(() => {
  vi.unstubAllGlobals();
  fetchMock.mockReset();
  replace.mockReset();
});

async function fill(email: string, password: string) {
  const user = userEvent.setup();
  if (email) await user.type(screen.getByLabelText("Email"), email);
  if (password) await user.type(screen.getByLabelText("Password"), password);
  await user.click(screen.getByRole("button", { name: "Sign in" }));
}

describe("SignInForm", () => {
  it("says what to fix on submit, without calling the API", async () => {
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("", "");
    expect(await screen.findByText("Enter your email address.")).toBeInTheDocument();
    expect(screen.getByText("Enter your password.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("checks the email's shape", async () => {
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma", "secret");
    expect(
      await screen.findByText("Enter an email address like name@example.com."),
    ).toBeInTheDocument();
  });

  it("does not show errors while the person is still typing", async () => {
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await userEvent.type(screen.getByLabelText("Email"), "ifeo");
    expect(screen.queryByText(/Enter an email address/)).not.toBeInTheDocument();
  });

  it("signs in, keeps the session in memory and opens the lab", async () => {
    fetchMock.mockResolvedValue(json(200, session));
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");

    await waitFor(() => expect(replace).toHaveBeenCalledWith("/l/tavnit/home"));
    const [url, init] = fetchMock.mock.calls[0]!;
    expect(url).toBe("/api/v1/auth/sign-in");
    expect(JSON.parse(String(init?.body))).toEqual({
      lab: "tavnit",
      email: "ifeoma@tavnit-labs.example",
      password: "tavnit-dev-2026",
    });
    expect(useSessionStore.getState().session?.user.fullName).toBe("Ifeoma Adeyemi");
  });

  it("on wrong credentials: one message, password cleared and focused, email kept", async () => {
    fetchMock.mockResolvedValue(
      json(401, {
        code: "invalid_credentials",
        message: "That email and password don't match. Try again or reset your password.",
      }),
    );
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "wrong");

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "That email and password don't match.",
    );
    const password = screen.getByLabelText("Password");
    await waitFor(() => expect(password).toHaveFocus());
    expect(password).toHaveValue("");
    expect(screen.getByLabelText("Email")).toHaveValue("ifeoma@tavnit-labs.example");
    expect(replace).not.toHaveBeenCalled();
  });

  it("too many attempts: says to wait, keeps the person on the form", async () => {
    fetchMock.mockResolvedValue(
      json(429, {
        code: "too_many_sign_in_attempts",
        message:
          "Too many sign-in attempts. Wait up to 10 minutes and try again, or ask your lab manager for help.",
      }),
    );
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");
    expect(await screen.findByRole("alert")).toHaveTextContent("Wait up to 10 minutes");
    expect(replace).not.toHaveBeenCalled();
  });

  it("explains a network failure in plain words", async () => {
    fetchMock.mockRejectedValue(new TypeError("Failed to fetch"));
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Can't reach the server. Check your connection and try again.",
    );
  });
  // ── Two-step sign-in (decision 024) ──────────────────────────────────────
  const QR = "data:image/svg+xml;base64,PHN2Zy8+";
  const CODES = Array.from({ length: 10 }, (_, i) => `ABCD-EFGH-JKMN-PQ${i}${i}`);

  async function enterCode(code: string, button: string) {
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("6-digit code"), code);
    await user.click(screen.getByRole("button", { name: button }));
  }

  it("a Manager's first sign-in sets up the app, shows recovery codes once, then opens the lab", async () => {
    fetchMock
      .mockResolvedValueOnce(
        json(200, {
          step: "setup",
          challenge: "challenge-token",
          setup: { secret: "JBSWY3DPEHPK3PXP", otpauth_uri: "otpauth://totp/x", qr_image: QR },
        }),
      )
      .mockResolvedValueOnce(json(200, { ...session, recovery_codes: CODES }));
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");

    expect(await screen.findByRole("img", { name: /QR code/ })).toHaveAttribute("src", QR);
    expect(screen.getByTestId("totp-key")).toHaveTextContent("JBSW Y3DP EHPK 3PXP");
    expect(useSessionStore.getState().session).toBeNull(); // nothing before the code
    // No recovery codes exist yet, so that way out isn't offered.
    expect(screen.queryByRole("button", { name: /recovery code/ })).not.toBeInTheDocument();

    await enterCode("123 456", "Turn on and continue");
    const [url, init] = fetchMock.mock.calls[1]!;
    expect(url).toBe("/api/v1/auth/verify");
    expect(JSON.parse(String(init?.body))).toEqual({
      lab: "tavnit",
      challenge: "challenge-token",
      code: "123456",
    });

    const list = await screen.findByRole("list", { name: "Recovery codes" });
    expect(list.querySelectorAll("li")).toHaveLength(10);
    const proceed = screen.getByRole("button", { name: "Continue to Tavnit Labs" });
    expect(proceed).toBeDisabled(); // not until they say the codes are saved
    expect(replace).not.toHaveBeenCalled();

    await userEvent.click(screen.getByLabelText("I've saved these codes somewhere safe"));
    await userEvent.click(proceed);
    expect(replace).toHaveBeenCalledWith("/l/tavnit/home");
    expect(useSessionStore.getState().session?.user.fullName).toBe("Ifeoma Adeyemi");
  });

  it("with 2FA on: the code signs in straight away", async () => {
    fetchMock
      .mockResolvedValueOnce(json(200, { step: "verify", challenge: "challenge-token" }))
      .mockResolvedValueOnce(json(200, session));
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");

    expect(await screen.findByText(/enter the 6-digit code for Tavnit Labs/)).toBeInTheDocument();
    await enterCode("123456", "Sign in");
    await waitFor(() => expect(replace).toHaveBeenCalledWith("/l/tavnit/home"));
  });

  it("a wrong code: says so, clears and focuses the field", async () => {
    fetchMock
      .mockResolvedValueOnce(json(200, { step: "verify", challenge: "challenge-token" }))
      .mockResolvedValueOnce(
        json(401, {
          code: "code_invalid",
          message: "That code didn't work. Check the time on your phone and try the newest code.",
          field: "code",
        }),
      );
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");
    await enterCode("000000", "Sign in");

    expect(await screen.findByRole("alert")).toHaveTextContent("That code didn't work.");
    const field = screen.getByLabelText("6-digit code");
    await waitFor(() => expect(field).toHaveFocus());
    expect(field).toHaveValue("");
  });

  it("an expired challenge goes back to the password step", async () => {
    fetchMock
      .mockResolvedValueOnce(json(200, { step: "verify", challenge: "challenge-token" }))
      .mockResolvedValueOnce(
        json(401, { code: "challenge_expired", message: "Sign-in took too long. Start again." }),
      );
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");
    await enterCode("123456", "Sign in");
    expect(await screen.findByLabelText("Email")).toBeInTheDocument();
  });

  it("a recovery code signs in and says how many are left", async () => {
    fetchMock
      .mockResolvedValueOnce(json(200, { step: "verify", challenge: "challenge-token" }))
      .mockResolvedValueOnce(json(200, { ...session, recovery_codes_left: 9 }));
    render(<SignInForm lab="tavnit" labName="Tavnit Labs" />);
    await fill("ifeoma@tavnit-labs.example", "tavnit-dev-2026");

    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Use a recovery code instead" }));
    await user.type(screen.getByLabelText("Recovery code"), "abcd efgh jkmn pqrs");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    const [url, init] = fetchMock.mock.calls[1]!;
    expect(url).toBe("/api/v1/auth/recover");
    expect(JSON.parse(String(init?.body))).toMatchObject({ recovery_code: "ABCDEFGHJKMNPQRS" });
    expect(await screen.findByText(/You have 9 recovery codes left/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Continue to Tavnit Labs" }));
    expect(replace).toHaveBeenCalledWith("/l/tavnit/home");
  });
});
