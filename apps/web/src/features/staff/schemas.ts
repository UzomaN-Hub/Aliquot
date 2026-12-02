import { z } from "zod";

const role = z.enum(["manager", "chief_scientist", "lab_scientist", "front_desk"]);
const section = z.enum(["chem_path", "haematology", "microbiology"]);
export type Role = z.infer<typeof role>;
export type Section = z.infer<typeof section>;

/** One person on the Staff page (app/modules/staff/schemas.py). */
export const staffMemberSchema = z.object({
  id: z.uuid(),
  full_name: z.string(),
  email: z.string(),
  roles: z.array(role),
  sections: z.array(section),
  status: z.enum(["invited", "active", "deactivated"]),
  two_factor: z.boolean(),
  last_login_at: z.string().nullable(),
  created_at: z.string(),
});
export type StaffMember = z.infer<typeof staffMemberSchema>;

export const staffWithLinkSchema = z.object({
  member: staffMemberSchema,
  invite_url: z.string().nullable(),
});
export type StaffWithLink = z.infer<typeof staffWithLinkSchema>;

export const sectionsSchema = z.array(section);

/** Roles whose work happens inside sections (ROLES.md). */
export const SECTION_ROLES: Role[] = ["chief_scientist", "lab_scientist"];
export const ROLE_ORDER: Role[] = ["manager", "chief_scientist", "lab_scientist", "front_desk"];

const assignment = {
  roles: z.array(role).min(1, "Choose at least one role."),
  sections: z.array(section),
};

function sectionsFit(values: { roles: Role[]; sections: Section[] }, ctx: z.RefinementCtx) {
  const needs = values.roles.some((r) => SECTION_ROLES.includes(r));
  if (needs && values.sections.length === 0) {
    ctx.addIssue({
      code: "custom",
      path: ["sections"],
      message: "Chief Scientists and Lab Scientists need at least one section.",
    });
  }
}

export const inviteStaffSchema = z
  .object({
    full_name: z.string().trim().min(1, "Enter their full name.").max(200),
    email: z
      .string()
      .trim()
      .min(1, "Enter their work email.")
      .pipe(z.email("Enter an email address like name@example.com.")),
    ...assignment,
  })
  .superRefine(sectionsFit);
export type InviteStaffValues = z.infer<typeof inviteStaffSchema>;

export const editAccessSchema = z
  .object({ full_name: z.string().trim().min(1, "Enter their full name.").max(200), ...assignment })
  .superRefine(sectionsFit);
export type EditAccessValues = z.infer<typeof editAccessSchema>;

export const reasonSchema = z.object({
  reason: z.string().trim().min(3, "Say why, in a few words. It goes in the audit log.").max(500),
});
export type ReasonValues = z.infer<typeof reasonSchema>;

/** Sections only mean something for scientists: drop them for other roles. */
export function cleanAssignment<T extends { roles: Role[]; sections: Section[] }>(values: T): T {
  const needs = values.roles.some((r) => SECTION_ROLES.includes(r));
  return { ...values, sections: needs ? values.sections : [] };
}
