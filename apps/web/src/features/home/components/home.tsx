"use client";

import { firstName, greeting, roleLabels, sectionLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import { BenchHome } from "./bench-home";
import { FrontDeskHome } from "./front-desk-home";
import { TodayFigures } from "./today";

/**
 * Home (PAGES.md 9). Content changes by role, and a person with two roles sees both:
 * - the Manager: today so far (decision 054), then the front desk lists;
 * - Front Desk: results to give out, samples to collect, requests to pay (053);
 * - scientists and Chief Scientists: their sections at the bench (054).
 */
export function Home() {
  const session = useSessionStore((state) => state.session);
  if (!session) return null;
  const { user, lab } = session;

  const sections = user.sections.map((section) => sectionLabels[section]);
  const where = sections.length > 0 ? sections.join(", ") : lab.name;

  const manager = user.roles.includes("manager");
  const desk = manager || user.roles.includes("front_desk");
  const chief = user.roles.includes("chief_scientist");
  const bench = chief || user.roles.includes("lab_scientist");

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
      {manager && <TodayFigures lab={lab.slug} />}
      {bench && <BenchHome lab={lab.slug} chief={chief} />}
      {desk && <FrontDeskHome lab={lab.slug} timezone={lab.timezone} />}
    </div>
  );
}
