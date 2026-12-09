# Result entry: versions, exact decimals, and flags you can trust

**Where it's used:**
- `apps/api/app/modules/results/` (`clinical.py` is the rules, `service.py` puts them together);
- `apps/api/migrations/versions/20261205_0015_results.py`;
- `apps/web/src/features/results/` (`clinical.ts` previews the same rules).

Decision 037.

## 1. Versions instead of edits
When a scientist corrects K from 6.5 to 4.3, we don't change the 6.5. We add a new row (version 2) and mark the old one "not current":

| version | value | flag | current |
| --- | --- | --- | --- |
| 1 | 6.5 | CH | no |
| 2 | 4.3 | N | yes |

**Why:** a report is a medical record. Months later someone may ask "what did the lab first say, and who changed it?". With versions, the answer is in the table.

**How the database enforces it:** the app's role has `INSERT` on `results`, but `UPDATE` only on the `is_current` column. Run `UPDATE results SET value_numeric = …` as the app and Postgres answers "permission denied". A test in `test_results_api.py` tries exactly that.

## 2. Exact decimals, never floats
Computers store 5.1 as 5.0999999999999996 in "floating point". Comparing that with a limit of 5.1 can flip a flag.

Python's `Decimal` and Postgres's `numeric` keep 5.1 as exactly 5.1, so all clinical comparisons use them.

Rounding is "half up" (4.25 → 4.3), done on the digits themselves. In the browser, `roundHalfUp` works on the text of the number, because `(1.005).toFixed(2)` gives "1.00" in JavaScript, not "1.01".

## 3. Snapshots
Each result row copies the unit and the range it was judged against. If the Manager changes the potassium range next month, last month's report still shows the range that was used, and its flag still makes sense.

## 4. Picking the range
1. Take the patient's **age in days on the day the sample was collected**, in the lab's timezone.
2. Keep ranges whose sex is the patient's or "any", and whose age band contains that age (from `age_min_days`, up to but not including `age_max_days`).
3. The catalogue refuses overlapping ranges, so at most one survives.
4. None survives (e.g. a child, with adult-only defaults)? Then **no flag**, and the screen says so. A missing flag is honest; a wrong one is dangerous.

## 5. Calculated values
| Value | Formula | When it's not calculated |
| --- | --- | --- |
| Anion gap | Na − (Cl + HCO₃) | Any input missing |
| eGFR | CKD-EPI 2021 (race-free), creatinine µmol/L ÷ 88.4 → mg/dL | Under 18 (the equation is for adults) |
| LDL | Total cholesterol − HDL − TG/2.2 | TG above 4.5 mmol/L |

They use the **stored, rounded** inputs: the numbers that will be on the report. The tests check each formula against values worked by hand, and the working is written in the test.

## 6. Two copies of the rules, one boss
The browser runs the same flag rules so the scientist sees **CH** the moment they type. The server runs them again on save and stores its own answer; the page then shows what the server stored.

Both copies are tested against the same cases, so they can't quietly drift apart.

## 7. Verify and release (decision 038)
- A sample with every value entered waits in its section's **verification queue**.
- A Chief Scientist reviews it beside the patient's **previous** values. Comparing a new potassium of 6.5 with last month's 3.9 catches swapped tubes and errors that a range check alone misses (a "delta check" done by eye).
- **Verify and release** records who verified and when. **Send back** returns it to the bench with a note. Saving it again (changed or not) sends it back to the queue.
- The previous value comes from one query with Postgres's `DISTINCT ON (parameter_id)`, ordered by release time newest first: "the first row for each parameter", i.e. the latest released value. In code: `.ext(distinct_on(Result.parameter_id))` in `results/repository.py`.

## 8. Amending after release (decision 039)
A released result may already be in a doctor's hands, so a correction must be **visible as a correction**:
- only the section's Chief Scientist amends, and a **reason** is required;
- each changed value becomes a new version **with the reason on it**; the released value stays in the table;
- the test is marked `amended`, and the review shows "was 6.5" beside the new value.

Entry and amendment run through the same function (`_apply` in `results/service.py`), so rounding, flags and calculated values can never differ between "entered" and "amended".

## 9. Haematology: absolute counts and a differential that adds up (decision 047)
**Absolute counts.** The analyzer gives the white cell count (WBC, ×10⁹/L) and each cell type as a percentage. Clinicians often need the absolute number: neutrophils = WBC × neutrophil % / 100. These are five more named formulas (`abs_neutrophils` … `abs_basophils`): calculated on the server (`results/clinical.py`), previewed in the browser (`results/clinical.ts`), and allowed by the database's CHECK list (migration 0023). As before, nothing calculated can be typed in.

**The differential must total 100%.** The five percentages describe the same 100 white cells. When all five are in, `differential_problem` refuses a save that doesn't add up (with 1% slack for rounding). The entry screen shows the running total under the FBC as you type, so a counting slip is caught before saving.

**Choices and text.** Blood group, genotype and the blood film use the catalogue's `choice` and `text` value types. A value not on the list is refused, the same as an unparseable number.

Tests: `app/modules/results/tests/test_haematology.py` (worked examples and the API), `apps/web/src/features/results/clinical.test.ts`, `apps/web/e2e/lab-haematology.spec.ts`.
