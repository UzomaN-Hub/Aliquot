import { z } from "zod";

const sex = z.enum(["M", "F"]);
export type Sex = z.infer<typeof sex>;

/** app/modules/patients/schemas.py */
export const patientSchema = z.object({
  id: z.uuid(),
  hospital_no: z.string().nullable(),
  surname: z.string(),
  other_names: z.string(),
  sex,
  date_of_birth: z.string(),
  dob_estimated: z.boolean(),
  phone: z.string().nullable(),
  email: z.string().nullable(),
  address: z.string().nullable(),
  created_at: z.string(),
  updated_at: z.string(),
});
export type Patient = z.infer<typeof patientSchema>;

const optional = (max: number) => z.string().trim().max(max);

/** Register form. Either a birth date or an age (FLOWS §3, decision 029). */
export const registerSchema = z
  .object({
    surname: z.string().trim().min(1, "Enter the surname.").max(100),
    other_names: z.string().trim().min(1, "Enter the other names.").max(200),
    // Starts empty ("Choose…"); only M or F get through.
    sex: z.string().refine((v) => v === "M" || v === "F", "Choose the sex."),
    ageKnownOnly: z.boolean(),
    date_of_birth: z.string(),
    age_value: z.string(),
    age_unit: z.enum(["years", "months", "days"]),
    phone: optional(30),
    hospital_no: optional(40),
    email: z
      .string()
      .trim()
      .max(254)
      .refine(
        (v) => v === "" || z.email().safeParse(v).success,
        "Enter an email like name@example.com.",
      ),
    address: optional(500),
  })
  .superRefine((values, ctx) => {
    if (values.ageKnownOnly) {
      if (!/^\d{1,3}$/.test(values.age_value)) {
        ctx.addIssue({
          code: "custom",
          path: ["age_value"],
          message: "Enter the age as a number.",
        });
      }
    } else if (!/^\d{4}-\d{2}-\d{2}$/.test(values.date_of_birth)) {
      ctx.addIssue({
        code: "custom",
        path: ["date_of_birth"],
        message: "Enter the date of birth, or tick that only the age is known.",
      });
    }
  });
/** What the form holds (sex may still be empty) and what it hands over (M or F). */
export type RegisterInput = z.input<typeof registerSchema>;
export type RegisterValues = z.output<typeof registerSchema>;

/** What POST /v1/patients takes (app/modules/patients/schemas.py RegisterRequest). */
export type RegisterBody = {
  surname: string;
  other_names: string;
  sex: Sex;
  date_of_birth?: string;
  age_value?: number;
  age_unit?: "years" | "months" | "days";
  phone?: string;
  hospital_no?: string;
  email?: string;
  address?: string;
  confirm_new: boolean;
};

/** What the API takes, from the form. Empty optional fields are left out. */
export function toRegisterBody(values: RegisterValues, confirmNew = false): RegisterBody {
  const blank = (v: string) => (v === "" ? undefined : v);
  return {
    surname: values.surname,
    other_names: values.other_names,
    sex: values.sex as Sex,
    ...(values.ageKnownOnly
      ? { age_value: Number(values.age_value), age_unit: values.age_unit }
      : { date_of_birth: values.date_of_birth }),
    phone: blank(values.phone),
    hospital_no: blank(values.hospital_no),
    email: blank(values.email),
    address: blank(values.address),
    confirm_new: confirmNew,
  };
}
