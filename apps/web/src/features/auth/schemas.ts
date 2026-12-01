import { z } from "zod";

/** Sign-in form. Messages follow DESIGN.md copy: say what to do, sentence case. */
export const signInSchema = z.object({
  email: z
    .string()
    .trim()
    .min(1, "Enter your email address.")
    .pipe(z.email("Enter an email address like name@example.com.")),
  password: z.string().min(1, "Enter your password."),
});

export type SignInValues = z.infer<typeof signInSchema>;

export const MIN_PASSWORD_LENGTH = 12;

/** First password from an invite (or a new one from a reset). */
export const setPasswordSchema = z
  .object({
    password: z
      .string()
      .min(
        MIN_PASSWORD_LENGTH,
        `Use at least ${MIN_PASSWORD_LENGTH} characters. A short sentence works well.`,
      ),
    confirm: z.string().min(1, "Type the password again."),
  })
  .refine((values) => values.password === values.confirm, {
    path: ["confirm"],
    message: "The two passwords don't match.",
  });
export type SetPasswordValues = z.infer<typeof setPasswordSchema>;

const role = z.enum(["manager", "chief_scientist", "lab_scientist", "front_desk"]);
const section = z.enum(["chem_path", "haematology", "microbiology"]);

/** What the API returns from sign-in and refresh (app/modules/auth/schemas.py). */
export const sessionResponseSchema = z.object({
  access_token: z.string().min(1),
  token_type: z.literal("bearer"),
  expires_in: z.number().int().positive(),
  user: z.object({
    id: z.uuid(),
    full_name: z.string(),
    email: z.string(),
    roles: z.array(role),
    sections: z.array(section),
  }),
  lab: z.object({ name: z.string(), slug: z.string(), timezone: z.string() }),
});

export type SessionResponse = z.infer<typeof sessionResponseSchema>;
export type Role = z.infer<typeof role>;
export type Section = z.infer<typeof section>;

// ── Two-step sign-in (decision 024) ─────────────────────────────────────
/** Step 1 for staff who need a code: a challenge instead of a session. */
export const twoStepSchema = z.object({
  step: z.enum(["verify", "setup"]),
  challenge: z.string(),
  setup: z
    .object({
      secret: z.string(),
      otpauth_uri: z.string(),
      // Only our own SVG data URI is accepted as an image source.
      qr_image: z.string().startsWith("data:image/svg+xml"),
    })
    .nullable()
    .optional(),
});
export type TwoStep = z.infer<typeof twoStepSchema>;

/** Sign-in answers with either a session or the next step. */
export const signInResponseSchema = z.union([twoStepSchema, sessionResponseSchema]);

/** After step 2: the session, plus new recovery codes (setup) or how many are left. */
export const verifiedSessionSchema = sessionResponseSchema.extend({
  recovery_codes: z.array(z.string()).nullable().optional(),
  recovery_codes_left: z.number().int().nullable().optional(),
});

export const codeSchema = z.object({
  code: z
    .string()
    .transform((value) => value.replace(/\s/g, ""))
    .pipe(z.string().regex(/^\d{6}$/, "Enter the 6 digits from your authenticator app.")),
});
export type CodeValues = z.input<typeof codeSchema>;
export type CodeOutput = z.output<typeof codeSchema>;

/** As typed from paper: any case, spaces or dashes. The API normalises it again. */
export const recoveryCodeSchema = z.object({
  recovery_code: z
    .string()
    .transform((value) => value.replace(/[\s-]/g, "").toUpperCase())
    .pipe(z.string().regex(/^[A-Z0-9]{16}$/, "Enter all 16 characters of one recovery code.")),
});
export type RecoveryCodeValues = z.input<typeof recoveryCodeSchema>;
export type RecoveryCodeOutput = z.output<typeof recoveryCodeSchema>;
