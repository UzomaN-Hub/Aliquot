"use client";

import { firstName, greeting, roleLabels, sectionLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import { FrontDeskHome } from "./front-desk-home";

/**
 * Home (PAGES.md 9, decision 053). Content changes by role: Front Desk (and the
 * Manager, who covers the desk) sees results to give out, samples to collect and
 * requests to pay.
 */
export function Home() {
  const session = useSessionStore((state) => state.session);
  if (!session) return null;
  const { user, lab } = session;

  const sections = user.sections.map((section) => sectionLabels[section]);
  const where = sections.length > 0 ? sections.join(", ") : lab.name;

  const desk = user.roles.some((role) => role === "front_desk" || role === "manager");

  return (
    <div className="flex flex-col gap-12">
      <div className="flex max-w-2xl flex-col gap-3">
        <h1 className="text-display font-medium">
          {greeting(lab.timezone)}, {firstName(user.fullName)}.
        </h1>
        <p className="text-body-lg text-ink-secondary">
          {user.roles.map((role) => roleLabels[role]).join(", ")} · {where}
        </p>
      </div>
      {desk && <FrontDeskHome lab={lab.slug} timezone={lab.timezone} />}
    </div>
  );
}
