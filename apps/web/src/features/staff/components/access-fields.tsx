"use client";

import type { FieldErrors, UseFormRegister } from "react-hook-form";

import { Checkbox } from "@/components/ui/choice";
import { roleLabels, sectionLabels } from "@/lib/format/labels";

import { ROLE_ORDER, SECTION_ROLES, type Role, type Section } from "../schemas";

const roleHints: Record<Role, string> = {
  manager: "Staff, catalogue, prices, branding, reports.",
  chief_scientist: "Enters, verifies and releases results in their sections.",
  lab_scientist: "Receives samples and enters results; never verifies.",
  front_desk: "Patients, requests, payment and labels.",
};

type AccessValues = { roles: Role[]; sections: Section[] };

/**
 * Roles, then sections (ROLES.md). Sections only show when a chosen role works in
 * them, and only the sections this lab runs. Native checkboxes: keyboard and screen
 * readers for free; errors sit under each group.
 */
export function AccessFields<T extends AccessValues>({
  register,
  errors,
  roles,
  available,
}: {
  register: UseFormRegister<T>;
  errors: FieldErrors<AccessValues>;
  roles: Role[];
  available: Section[];
}) {
  const reg = register as unknown as UseFormRegister<AccessValues>;
  const showSections = roles.some((role) => SECTION_ROLES.includes(role));

  return (
    <>
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-2 text-body font-medium">Roles</legend>
        {ROLE_ORDER.map((role) => (
          <Checkbox
            key={role}
            label={roleLabels[role]}
            hint={roleHints[role]}
            value={role}
            {...reg("roles")}
          />
        ))}
        {errors.roles?.message && (
          <p role="alert" className="mt-1 text-body text-eosin-text">
            {errors.roles.message}
          </p>
        )}
      </fieldset>

      {showSections && (
        <fieldset className="flex animate-rise flex-col gap-1">
          <legend className="mb-2 text-body font-medium">Sections</legend>
          {available.map((section) => (
            <Checkbox
              key={section}
              label={sectionLabels[section]}
              value={section}
              {...reg("sections")}
            />
          ))}
          {available.length === 0 && (
            <p className="text-body text-ink-secondary">
              This lab has no sections switched on yet.
            </p>
          )}
          {errors.sections?.message && (
            <p role="alert" className="mt-1 text-body text-eosin-text">
              {errors.sections.message}
            </p>
          )}
        </fieldset>
      )}
    </>
  );
}
