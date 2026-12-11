import { z } from "zod";

/** app/modules/micro/schemas.py (decision 056). */
export const gramValues = ["pos", "neg", "n/a"] as const;
export type Gram = (typeof gramValues)[number];
export const gramLabels: Record<Gram, string> = {
  pos: "Gram-positive",
  neg: "Gram-negative",
  "n/a": "Not Gram-stained",
};

export const organismSchema = z.object({
  id: z.string(),
  name: z.string(),
  gram: z.enum(gramValues),
  active: z.boolean(),
});
export const antibioticSchema = z.object({
  id: z.string(),
  name: z.string(),
  drug_class: z.string(),
  active: z.boolean(),
});
export const panelSchema = z.object({
  id: z.string(),
  name: z.string(),
  active: z.boolean(),
  antibiotic_ids: z.array(z.string()),
});
export const microListsSchema = z.object({
  organisms: z.array(organismSchema),
  antibiotics: z.array(antibioticSchema),
  panels: z.array(panelSchema),
});
export const listsLoadedSchema = z.object({
  organisms: z.number().int(),
  antibiotics: z.number().int(),
  panels: z.number().int(),
});

export type Organism = z.infer<typeof organismSchema>;
export type Antibiotic = z.infer<typeof antibioticSchema>;
export type Panel = z.infer<typeof panelSchema>;
export type MicroLists = z.infer<typeof microListsSchema>;

export const nameField = z
  .string()
  .trim()
  .min(2, "Enter at least 2 characters.")
  .max(120, "Keep it to 120 characters.");
