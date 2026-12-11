// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import type { LabLanding } from "@/lib/tenancy/landing";

import { LabLandingPage } from "./lab-landing";

const lab: LabLanding = {
  name: "Stark Labs",
  slug: "starklabs",
  status: "active",
  logo_version: null,
  background_version: "abc",
  address: "12 Example Crescent, Ikeja",
  phone: "+234 800 000 0000",
  email: null,
  template: "classic",
  statement: "Accurate results, on time.",
  about: "A fictional lab.\nOpen every day.",
  mission: "Every result right.",
  vision: null,
};

const show = (over: Partial<LabLanding> = {}) =>
  render(<LabLandingPage lab={{ ...lab, ...over }} poweredBy="Powered by Aliquot" />);

describe("A lab's landing page (decision 055)", () => {
  it.each(["classic", "split", "simple"] as const)(
    "%s: the name, statement, Sign in, and only the parts the lab wrote",
    (template) => {
      show({ template });
      expect(screen.getByRole("heading", { level: 1, name: "Stark Labs" })).toBeInTheDocument();
      expect(screen.getByText("Accurate results, on time.")).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
        "href",
        "/l/starklabs/sign-in",
      );
      expect(screen.getByRole("heading", { name: "About us" })).toBeInTheDocument();
      expect(screen.getByRole("heading", { name: "Our mission" })).toBeInTheDocument();
      expect(screen.queryByRole("heading", { name: "Our vision" })).toBeNull(); // not written
      expect(screen.getByText("12 Example Crescent, Ikeja")).toBeInTheDocument();
    },
  );

  it("a suspended lab offers no sign-in and says why", () => {
    show({ status: "suspended" });
    expect(screen.queryByRole("link", { name: "Sign in" })).toBeNull();
    expect(screen.getByText(/unavailable right now/)).toBeInTheDocument();
  });

  it("what the lab wrote is shown as text, never as HTML", () => {
    const { container } = show({ about: "<img src=x onerror=alert(1)>" });
    expect(screen.getByText("<img src=x onerror=alert(1)>")).toBeInTheDocument();
    expect(container.querySelector("img[src='x']")).toBeNull();
  });

  it("a brand-new lab's page is just its name and Sign in", () => {
    show({ statement: null, about: null, mission: null, background_version: null });
    expect(screen.getByRole("heading", { level: 1, name: "Stark Labs" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { level: 2 })).toBeNull();
    expect(screen.getByRole("link", { name: "Sign in" })).toBeInTheDocument();
  });
});
