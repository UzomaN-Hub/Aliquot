# 047: Haematology results

**Date:** 2026-12-09 · **Status:** Accepted

## Context
SCOPE, Haematology:
- FBC with all analyzer parameters, plus a differential count;
- blood film comment (structured + free text) and ESR;
- blood group and Hb genotype (categorical results).

PAGES 22 is the haematology entry screen. Stage 11's gate: "FBC resulted and delivered". The engine built for chemical pathology already covers most of it:
- versioned results, ranges by sex and age, flags, calculated values;
- choice and text parameters;
- verification, PDF reports, patient links, critical alerts.

## Decision
- **Default tests** (copied into a lab's own catalogue only when its Manager loads the defaults; decision 028), all on one **EDTA tube**, so a request for FBC + film + group + genotype is one container to collect:
  - **FBC:** WBC, RBC, Hb, HCT (PCV), MCV, MCH, MCHC, RDW-CV, platelets; the five differential percentages; and the five **absolute counts**, calculated.
  - **ESR** (Westergren, mm/hr), with separate limits for men and women.
  - **Blood film:** red cells, white cells and platelets as choices, malaria parasites (Not seen / Seen), and a free-text comment.
  - **Blood group:** ABO and RhD as choices.
  - **Hb genotype:** AA, AS, AC, SS, SC, CC.
- **Reference ranges** are current published adult intervals (18 years and over), by sex where it matters (RBC, Hb, HCT, ESR). They are **starting values for each lab to review and change** (Uzoma, 9 Dec 2026). Nothing reads ranges from code at result time.
  - Many healthy Nigerians have lower neutrophil counts than European intervals suggest (benign ethnic neutropenia). Labs should set their own lower neutrophil limit.
  - Children get "No range for this age" until the lab adds paediatric ranges. This is safer than flagging a child against adult limits.
- **Critical limits** (starting values): Hb ≤ 7.0 or ≥ 20.0 g/dL, platelets ≤ 20 or ≥ 1000, WBC ≤ 2.0 or ≥ 30.0, HCT ≤ 20 or ≥ 60, absolute neutrophils ≤ 0.50. They open critical alerts exactly as in chemistry (decision 045).
- **Absolute counts** are calculated as WBC × percentage / 100.
  - These are five new named formulas, added to the database's list of allowed formulas (migration 0023), calculated on the server and previewed live in the browser.
  - They are rounded to 2 decimal places like any other value.
- **The differential must total 100%** once all five percentages are entered: the save is refused otherwise ("The differential adds up to 102.5%"). Each percentage is rounded to 0.1, so 99–101 is accepted.
  - The entry screen shows the running total under the FBC as you type, in Eosin when it's off. A slip is seen before saving, not after.
- **Units** such as ×10⁹/L keep their real spelling. Our report fonts lack superscript digits, so the PDF sets them as true superscripts of ordinary digits (`<sup>9</sup>`), all in our font. A test checks every default unit prints.

## Alternatives considered
- **Calculate MCV, MCH and MCHC from Hb, RBC and HCT:** analyzers measure or derive these themselves and print them. Re-deriving them would contradict the analyzer's printout when its inputs are rounded differently.
- **Let the differential be any total:** a manual count that adds up to 103 cells is a counting slip. Catching it at entry is cheap; catching it after release is an amendment.
- **Separate tubes for ESR (citrate):** some labs use citrate; most Nigerian labs run modified Westergren from EDTA. The lab can change the specimen in its catalogue.

## Consequences
- **Stage 11's gate** ("FBC resulted and delivered") is met by this change plus the existing verification, PDF and patient-link steps, which are section-agnostic.
- **Uzoma should review the haematology ranges**, as he did the chemistry ones.
- Next is the full test on staging (testing checkpoint), then messaging.
