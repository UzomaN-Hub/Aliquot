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

// ── The worksheet (decision 057): app/modules/micro/schemas.py ───────────
const short = z.string().nullable();

export const gramFindingSchema = z.object({
  reaction: z.enum(["pos", "neg"]),
  shape: z.enum(["cocci", "bacilli", "coccobacilli", "diplococci"]),
  arrangement: z.enum(["clusters", "chains", "pairs", "singles"]).nullable(),
  amount: z.enum(["scanty", "few", "moderate", "many"]),
});
export type GramFinding = z.infer<typeof gramFindingSchema>;

export const cultureResults = [
  ["pending", "Plates not read yet"],
  ["no_growth", "No growth"],
  ["growth", "Growth"],
  ["mixed_growth", "Mixed growth"],
  ["contaminated", "Contaminated"],
] as const;

export const susceptibilitySchema = z.object({
  antibiotic_id: z.string(),
  antibiotic: z.string(),
  result: z.enum(["S", "I", "R"]).nullable(),
  zone_mm: z.number().int().nullable(),
  mic: z.string().nullable(),
});
export type Susceptibility = z.infer<typeof susceptibilitySchema>;

export const isolateSchema = z.object({
  organism_id: z.string(),
  organism: z.string(),
  gram: z.string(),
  growth: z.enum(["scanty", "light", "moderate", "heavy"]),
  colony_count: z.string().nullable(),
  panel: z.string().nullable(),
  susceptibilities: z.array(susceptibilitySchema),
});
export type Isolate = z.infer<typeof isolateSchema>;

export const microWorkSchema = z.object({
  macroscopy: z.object({ appearance: short, note: short }),
  microscopy: z.object({
    pus_cells: short,
    red_cells: short,
    epithelial_cells: short,
    yeast_cells: short,
    casts: short,
    crystals: short,
    parasites: short,
    other: short,
  }),
  gram_stain: z.array(gramFindingSchema),
  culture: z.object({
    result: z.enum(["pending", "no_growth", "growth", "mixed_growth", "contaminated"]),
    media: z.array(z.string()),
    incubated_hours: z.number().int().nullable(),
    note: short,
  }),
  // Older versions saved before Stage 13 have no isolates.
  isolates: z.array(isolateSchema).default([]),
  comment: short,
});
export type MicroWork = z.infer<typeof microWorkSchema>;

export const microSheetSchema = z.object({
  sample_id: z.string(),
  barcode: z.string(),
  section: z.enum(["chem_path", "haematology", "microbiology"]),
  status: z.string(),
  is_stat: z.boolean(),
  specimen_name: z.string(),
  received_at: z.string().nullable(),
  due_at: z.string().nullable(),
  lab_no: z.string(),
  clinical_details: z.string().nullable(),
  patient_name: z.string(),
  sex: z.enum(["M", "F"]),
  date_of_birth: z.string(),
  tests: z.array(
    z.object({
      test_id: z.string(),
      code: z.string(),
      name: z.string(),
      status: z.string(),
      stage: z.string(),
      version: z.number().int(),
      work: microWorkSchema,
      history: z.array(
        z.object({
          version: z.number().int(),
          stage: z.string(),
          entered_by: z.string(),
          entered_at: z.string(),
          reason: z.string().nullable().default(null),
        }),
      ),
      // Decision 059: who sent the reports out, and when.
      preliminary_at: z.string().nullable().default(null),
      preliminary_by: z.string().nullable().default(null),
      verified_by: z.string().nullable().default(null),
      released_at: z.string().nullable().default(null),
    }),
  ),
});
export type MicroSheet = z.infer<typeof microSheetSchema>;
export const readySchema = z.object({ status: z.string() });

export const stageLabels: Record<string, string> = {
  microscopy: "Microscopy",
  culture: "Culture read",
  identification: "Organism identified",
  sensitivity: "Sensitivities read",
};
