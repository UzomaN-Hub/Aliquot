"use client";

import { useQueryClient } from "@tanstack/react-query";
import Link from "next/link";
import { useState, type FormEvent, type ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/choice";
import { Field, FieldRow, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";
import { formatAge, labToday, sexLabels } from "@/lib/format/patients";
import { useSessionStore } from "@/stores/session";

import { ReportsPanel } from "@/features/delivery/components/reports-panel";

import {
  amendWork,
  releaseFinal,
  saveWork,
  sendBack,
  sendForVerification,
  sendPreliminary,
} from "../api";
import { sheetKeys, useMicroSheet } from "../queries";
import {
  cultureResults,
  stageLabels,
  type GramFinding,
  type MicroSheet,
  type MicroWork,
} from "../schemas";
import { Isolates } from "./isolates";

/** Media most labs plate on; a lab's own others go in the culture note. */
const MEDIA = [
  "Blood agar",
  "Chocolate agar",
  "MacConkey agar",
  "CLED agar",
  "Sabouraud agar",
  "XLD agar",
  "Selenite broth",
] as const;

const microscopyFields = [
  ["pus_cells", "Pus cells", "e.g. 10-15 /HPF"],
  ["red_cells", "Red cells", "e.g. 2-4 /HPF"],
  ["epithelial_cells", "Epithelial cells", "e.g. Few"],
  ["yeast_cells", "Yeast cells", "e.g. Not seen"],
  ["casts", "Casts", "e.g. Nil"],
  ["crystals", "Crystals", "e.g. Calcium oxalate"],
  ["parasites", "Parasites", "e.g. Trichomonas vaginalis seen"],
  ["other", "Other", "Anything else seen"],
] as const;

/** [a, b, c, d, e] → [[a, b], [c, d], [e]]: one row of two fields at a time. */
function pairs<T>(items: readonly T[]): T[][] {
  const rows: T[][] = [];
  for (let i = 0; i < items.length; i += 2) rows.push(items.slice(i, i + 2));
  return rows;
}

const newFinding: GramFinding = {
  reaction: "neg",
  shape: "bacilli",
  arrangement: null,
  amount: "few",
};

/**
 * The microbiology workbench (PAGES 23, decision 057): a culture recorded over days.
 * Day one: macroscopy, microscopy and the Gram stain, plates set up. Next day: the
 * plates read. Each save keeps the whole worksheet as a new version, never changing an
 * old one; when every test's culture is read the sample goes to verification.
 */
export function Workbench({ sampleId }: { sampleId: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const timezone = session?.lab.timezone ?? "Africa/Lagos";
  const sheet = useMicroSheet(lab, sampleId);
  // Which test was just saved: its form remounts on the new version (keyed by it), so
  // the "Saved" message lives here.
  const [justSaved, setJustSaved] = useState<string | null>(null);

  if (sheet.isPending) {
    return (
      <SkeletonGroup label="Loading the workbench">
        <div className="flex max-w-4xl flex-col gap-4">
          <Skeleton className="h-10 w-72" />
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (sheet.isError) return <FormError message={sheet.error.message} />;
  const data = sheet.data;
  const today = labToday(timezone);
  const chief = session?.user.roles.includes("chief_scientist") ?? false;
  // A Chief Scientist reviewing a sample sent for verification: "Verify and release" is
  // the one main action on the screen, so saving work becomes a secondary one.
  const reviewing = chief && data.status === "resulted";
  const reported = data.tests.some((t) => t.status !== "in_progress");

  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <header className="flex flex-col gap-2">
        <Link
          href={`/l/${lab}/worklist?section=microbiology`}
          className="text-body text-ink-secondary hover:text-ink"
        >
          ← Worklist
        </Link>
        <h1 className="font-mono text-title font-medium">{data.barcode}</h1>
        <p className="text-body-lg">
          {data.patient_name} · {sexLabels[data.sex]} · {formatAge(data.date_of_birth, today)}
        </p>
        <p className="text-body text-ink-secondary">
          {data.lab_no} · {data.specimen_name}
          {data.received_at && ` · received ${formatDateTime(data.received_at, timezone)}`}
          {data.is_stat && <span className="font-semibold text-eosin-text"> · STAT</span>}
        </p>
        {data.clinical_details && (
          <p className="text-body text-ink-secondary">Clinical details: {data.clinical_details}</p>
        )}
      </header>

      {chief && <ChiefActions lab={lab} sheet={data} />}

      {data.tests.map((test) => (
        <TestWork
          key={`${test.test_id}-${test.version}`}
          lab={lab}
          sheet={data}
          test={test}
          chief={chief}
          secondarySave={reviewing}
          justSaved={justSaved === test.test_id}
          onSaved={(saved) => setJustSaved(saved ? test.test_id : null)}
        />
      ))}

      <Ready lab={lab} sheet={data} />

      {reported && (
        <section aria-label="Reports" className="flex flex-col gap-3 border-t border-hairline pt-6">
          <h2 className="text-title font-medium">Reports</h2>
          <ReportsPanel lab={lab} sampleId={data.sample_id} timezone={timezone} />
        </section>
      )}
    </div>
  );
}

type Test = MicroSheet["tests"][number];

function TestWork({
  lab,
  sheet,
  test,
  chief,
  secondarySave,
  justSaved,
  onSaved,
}: {
  lab: string;
  sheet: MicroSheet;
  test: Test;
  chief: boolean;
  secondarySave: boolean;
  justSaved: boolean;
  onSaved: (saved: boolean) => void;
}) {
  const timezone = useSessionStore((state) => state.session?.lab.timezone ?? "Africa/Lagos");
  const queryClient = useQueryClient();
  // The form starts from the current version; a save makes the next one.
  const [work, setWork] = useState<MicroWork>(test.work);
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<{ message: string; stale: boolean } | null>(null);
  // After the final report the work is locked; a Chief Scientist may amend it, with a
  // reason, which makes a new version and an amended report (decision 059).
  const [amending, setAmending] = useState(false);
  const [reason, setReason] = useState("");
  const open = ["received", "in_progress", "resulted"].includes(sheet.status) || amending;
  const set = (change: (w: MicroWork) => MicroWork) => {
    if (justSaved) onSaved(false);
    setWork(change);
  };
  // Kept as typed (a trailing space is how the next word starts); trimmed on save.
  const text = (value: string) => (value === "" ? null : value);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    setPending(true);
    try {
      if (amending && reason.trim().length < 3) {
        setError({ message: "Give the reason for the amendment.", stale: false });
        return;
      }
      const fresh = amending
        ? await amendWork(
            lab,
            sheet.sample_id,
            test.test_id,
            tidy(work),
            test.version,
            reason.trim(),
          )
        : await saveWork(lab, sheet.sample_id, test.test_id, tidy(work), test.version);
      onSaved(true);
      queryClient.setQueryData(sheetKeys.sheet(lab, sheet.sample_id), fresh);
    } catch (failure) {
      const apiError = toApiError(failure);
      setError({ message: apiError.message, stale: apiError.code === "changed" });
    } finally {
      setPending(false);
    }
  }

  const latest = test.history[0];
  return (
    <form
      noValidate
      onSubmit={(e) => void submit(e)}
      aria-label={test.name}
      className="flex flex-col gap-8 border-t border-hairline pt-6"
    >
      <div className="flex flex-col gap-1">
        <h2 className="text-title font-medium">{test.name}</h2>
        <p className="text-body text-ink-secondary">
          {latest
            ? `${stageLabels[test.stage] ?? test.stage} · version ${test.version}, saved by ${latest.entered_by}, ${formatDateTime(latest.entered_at, timezone)}`
            : "Nothing saved yet."}
        </p>
        {test.released_at ? (
          <p className="text-body text-ink-secondary">
            {test.status === "amended" ? "Amended. " : ""}Released by {test.verified_by},{" "}
            {formatDateTime(test.released_at, timezone)}.
          </p>
        ) : (
          test.preliminary_at && (
            <p className="text-body text-ink-secondary">
              Preliminary report sent by {test.preliminary_by},{" "}
              {formatDateTime(test.preliminary_at, timezone)}.
            </p>
          )
        )}
        {chief && sheet.status === "released" && !amending && (
          <div>
            <Button variant="link" onClick={() => setAmending(true)}>
              Amend this report
            </Button>
          </div>
        )}
      </div>
      {error && (
        <div className="flex flex-col items-start gap-2">
          <FormError message={error.message} />
          {error.stale && (
            <Button
              variant="link"
              onClick={() =>
                void queryClient.invalidateQueries({
                  queryKey: sheetKeys.sheet(lab, sheet.sample_id),
                })
              }
            >
              Reload their work
            </Button>
          )}
        </div>
      )}

      <Part title="Macroscopy">
        <FieldRow>
          <Field label="Appearance" hint="e.g. Clear, Turbid, Bloody, Formed, Watery">
            <Input
              maxLength={120}
              disabled={!open}
              value={work.macroscopy.appearance ?? ""}
              onChange={(e) =>
                set((w) => ({
                  ...w,
                  macroscopy: { ...w.macroscopy, appearance: text(e.target.value) },
                }))
              }
            />
          </Field>
          <Field label="Macroscopy note">
            <Input
              maxLength={300}
              disabled={!open}
              value={work.macroscopy.note ?? ""}
              onChange={(e) =>
                set((w) => ({ ...w, macroscopy: { ...w.macroscopy, note: text(e.target.value) } }))
              }
            />
          </Field>
        </FieldRow>
      </Part>

      <Part title="Microscopy" hint="Leave out what doesn't apply to this specimen.">
        {/* One FieldRow per pair, so each line of fields lines up (decision 071). */}
        <div className="flex flex-col gap-4">
          {pairs(microscopyFields).map((pair) => (
            <FieldRow key={pair.map(([key]) => key).join("+")}>
              {pair.map(([key, label, hint]) => (
                <Field key={key} label={label} hint={hint}>
                  <Input
                    maxLength={120}
                    disabled={!open}
                    value={work.microscopy[key] ?? ""}
                    onChange={(e) =>
                      set((w) => ({
                        ...w,
                        microscopy: { ...w.microscopy, [key]: text(e.target.value) },
                      }))
                    }
                  />
                </Field>
              ))}
            </FieldRow>
          ))}
        </div>
      </Part>

      <Part title="Gram stain">
        {work.gram_stain.length === 0 && (
          <p className="text-body text-ink-muted">No organisms recorded on the Gram stain.</p>
        )}
        {work.gram_stain.map((finding, index) => (
          <GramRow
            key={index}
            index={index}
            finding={finding}
            disabled={!open}
            onChange={(next) =>
              set((w) => ({
                ...w,
                gram_stain: w.gram_stain.map((f, i) => (i === index ? next : f)),
              }))
            }
            onRemove={() =>
              set((w) => ({ ...w, gram_stain: w.gram_stain.filter((_, i) => i !== index) }))
            }
          />
        ))}
        {open && work.gram_stain.length < 6 && (
          <div>
            <Button
              variant="link"
              onClick={() => set((w) => ({ ...w, gram_stain: [...w.gram_stain, newFinding] }))}
            >
              Add what the Gram stain shows
            </Button>
          </div>
        )}
      </Part>

      <Part title="Culture">
        <FieldRow>
          <Field label="Culture result">
            <Select
              disabled={!open}
              value={work.culture.result}
              onChange={(e) =>
                set((w) => ({
                  ...w,
                  culture: {
                    ...w.culture,
                    result: e.target.value as MicroWork["culture"]["result"],
                  },
                }))
              }
            >
              {cultureResults.map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Incubated (hours)" hint="e.g. 24, 48">
            <Input
              mono
              inputMode="numeric"
              disabled={!open}
              value={work.culture.incubated_hours ?? ""}
              onChange={(e) => {
                const hours = e.target.value.replace(/\D/g, "").slice(0, 3);
                set((w) => ({
                  ...w,
                  culture: { ...w.culture, incubated_hours: hours ? Number(hours) : null },
                }));
              }}
            />
          </Field>
        </FieldRow>
        <fieldset className="flex flex-col gap-1">
          <legend className="mb-1 text-body font-medium">Media</legend>
          <div className="grid gap-x-6 sm:grid-cols-3">
            {MEDIA.map((medium) => (
              <Checkbox
                key={medium}
                label={medium}
                disabled={!open}
                checked={work.culture.media.includes(medium)}
                onChange={(e) =>
                  set((w) => ({
                    ...w,
                    culture: {
                      ...w.culture,
                      media: e.target.checked
                        ? [...w.culture.media, medium]
                        : w.culture.media.filter((m) => m !== medium),
                    },
                  }))
                }
              />
            ))}
          </div>
        </fieldset>
        <Field label="Culture note" hint="e.g. Colony count, other media, why contaminated">
          <Input
            maxLength={300}
            disabled={!open}
            value={work.culture.note ?? ""}
            onChange={(e) =>
              set((w) => ({ ...w, culture: { ...w.culture, note: text(e.target.value) } }))
            }
          />
        </Field>
      </Part>

      {(["growth", "mixed_growth"].includes(work.culture.result) || work.isolates.length > 0) && (
        <Part
          title="Organisms and sensitivities"
          hint="From your lab's lists. Pick a panel to fill in its antibiotics, then read each one."
        >
          <Isolates
            lab={lab}
            isolates={work.isolates}
            disabled={!open}
            onChange={(isolates) => set((w) => ({ ...w, isolates }))}
          />
        </Part>
      )}

      <Field label="Comment" hint="For the report, e.g. Repeat specimen advised.">
        <Textarea
          rows={3}
          maxLength={1000}
          disabled={!open}
          value={work.comment ?? ""}
          onChange={(e) => set((w) => ({ ...w, comment: text(e.target.value) }))}
        />
      </Field>

      {amending && (
        <Field
          label="Reason for the amendment"
          hint="Printed on the amended report, e.g. Ciprofloxacin zone misread."
        >
          <Textarea
            rows={2}
            maxLength={500}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
          />
        </Field>
      )}

      {open && (
        <div className="flex items-center gap-6 border-t border-hairline pt-6">
          {amending ? (
            <>
              <Button type="submit" size="lg" pending={pending} pendingLabel="Saving…">
                Save the amendment
              </Button>
              <Button variant="link" onClick={() => setAmending(false)}>
                Cancel
              </Button>
            </>
          ) : (
            <Button
              type="submit"
              size="lg"
              variant={secondarySave ? "link" : "primary"}
              pending={pending}
              pendingLabel="Saving…"
            >
              Save work
            </Button>
          )}
          <span role="status" className="text-body text-ink-secondary">
            {justSaved ? `Saved as version ${test.version}.` : ""}
          </span>
        </div>
      )}

      {test.history.length > 1 && (
        <details className="text-body">
          <summary className="cursor-pointer text-ink-secondary">
            Every version ({test.history.length})
          </summary>
          <ul className="mt-2 flex flex-col gap-1">
            {test.history.map((h) => (
              <li key={h.version} className="text-ink-secondary">
                Version {h.version} · {stageLabels[h.stage] ?? h.stage} · {h.entered_by},{" "}
                {formatDateTime(h.entered_at, timezone)}
              </li>
            ))}
          </ul>
        </details>
      )}
    </form>
  );
}

/** Every typed text trimmed, and blank becomes "not recorded" (null). */
function tidy(work: MicroWork): MicroWork {
  const t = (value: string | null) => value?.trim() || null;
  return {
    ...work,
    macroscopy: { appearance: t(work.macroscopy.appearance), note: t(work.macroscopy.note) },
    microscopy: Object.fromEntries(
      Object.entries(work.microscopy).map(([key, value]) => [key, t(value)]),
    ) as MicroWork["microscopy"],
    culture: { ...work.culture, note: t(work.culture.note) },
    isolates: work.isolates.map((i) => ({ ...i, colony_count: t(i.colony_count) })),
    comment: t(work.comment),
  };
}

function GramRow({
  index,
  finding,
  disabled,
  onChange,
  onRemove,
}: {
  index: number;
  finding: GramFinding;
  disabled: boolean;
  onChange: (next: GramFinding) => void;
  onRemove: () => void;
}) {
  const n = index + 1;
  return (
    <div role="group" aria-label={`Gram finding ${n}`} className="flex flex-wrap items-end gap-4">
      <Field label={`Reaction ${n}`}>
        <Select
          disabled={disabled}
          value={finding.reaction}
          onChange={(e) =>
            onChange({ ...finding, reaction: e.target.value as GramFinding["reaction"] })
          }
        >
          <option value="pos">Gram-positive</option>
          <option value="neg">Gram-negative</option>
        </Select>
      </Field>
      <Field label={`Shape ${n}`}>
        <Select
          disabled={disabled}
          value={finding.shape}
          onChange={(e) => onChange({ ...finding, shape: e.target.value as GramFinding["shape"] })}
        >
          <option value="cocci">Cocci</option>
          <option value="bacilli">Bacilli (rods)</option>
          <option value="coccobacilli">Coccobacilli</option>
          <option value="diplococci">Diplococci</option>
        </Select>
      </Field>
      <Field label={`Arrangement ${n}`}>
        <Select
          disabled={disabled}
          value={finding.arrangement ?? ""}
          onChange={(e) =>
            onChange({
              ...finding,
              arrangement: (e.target.value || null) as GramFinding["arrangement"],
            })
          }
        >
          <option value="">Not stated</option>
          <option value="clusters">In clusters</option>
          <option value="chains">In chains</option>
          <option value="pairs">In pairs</option>
          <option value="singles">Single</option>
        </Select>
      </Field>
      <Field label={`Amount ${n}`}>
        <Select
          disabled={disabled}
          value={finding.amount}
          onChange={(e) =>
            onChange({ ...finding, amount: e.target.value as GramFinding["amount"] })
          }
        >
          <option value="scanty">Scanty</option>
          <option value="few">Few</option>
          <option value="moderate">Moderate</option>
          <option value="many">Many</option>
        </Select>
      </Field>
      {!disabled && (
        <Button variant="link" onClick={onRemove}>
          Remove
        </Button>
      )}
    </div>
  );
}

function Part({ title, hint, children }: { title: string; hint?: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-4" aria-label={title}>
      <div className="flex flex-col gap-1">
        <h3 className="text-body-lg font-semibold">{title}</h3>
        {hint && <p className="text-caption text-ink-muted">{hint}</p>}
      </div>
      {children}
    </section>
  );
}

/**
 * The Chief Scientist's part (decision 059). While the culture grows: a preliminary
 * report (e.g. the Gram stain on day one), which may be sent again as work moves on.
 * Once sent for verification: verify and release the final report, or send it back.
 */
function ChiefActions({ lab, sheet }: { lab: string; sheet: MicroSheet }) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [backing, setBacking] = useState(false);
  const [note, setNote] = useState("");
  if (!["received", "in_progress", "resulted"].includes(sheet.status)) return null;
  const allSaved = sheet.tests.every((t) => t.version > 0);

  async function run(name: string, call: () => Promise<MicroSheet>, message: string) {
    setError(null);
    setDone(null);
    setPending(name);
    try {
      queryClient.setQueryData(sheetKeys.sheet(lab, sheet.sample_id), await call());
      setDone(message);
      setBacking(false);
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPending(null);
    }
  }

  return (
    <section
      aria-label="Chief Scientist"
      className="flex flex-col items-start gap-3 rounded-panel border border-hairline p-4"
    >
      <FormError message={error} />
      {done && (
        <p role="status" className="text-body text-ink-secondary">
          {done}
        </p>
      )}
      {sheet.status === "resulted" ? (
        <>
          <p className="text-body">
            Sent for verification. Check the work below, then release the final report. After
            release, changes are amendments with a reason.
          </p>
          <div className="flex flex-wrap items-center gap-6">
            <Button
              size="lg"
              pending={pending === "release"}
              pendingLabel="Releasing…"
              onClick={() =>
                void run(
                  "release",
                  () => releaseFinal(lab, sheet.sample_id),
                  "Verified and released. The final report is being made.",
                )
              }
            >
              Verify and release
            </Button>
            {!backing && (
              <Button variant="link" onClick={() => setBacking(true)}>
                Send back
              </Button>
            )}
          </div>
          {backing && (
            <div className="flex w-full max-w-xl flex-col items-start gap-2">
              <Field label="What to check or redo">
                <Textarea
                  rows={2}
                  maxLength={500}
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                />
              </Field>
              <div className="flex gap-6">
                <Button
                  variant="link"
                  disabled={note.trim().length < 3}
                  pending={pending === "back"}
                  pendingLabel="Sending…"
                  onClick={() =>
                    void run(
                      "back",
                      () => sendBack(lab, sheet.sample_id, note.trim()),
                      "Sent back to the bench with your note.",
                    )
                  }
                >
                  Send back to the bench
                </Button>
                <Button variant="link" onClick={() => setBacking(false)}>
                  Cancel
                </Button>
              </div>
            </div>
          )}
        </>
      ) : (
        <p className="text-body text-ink-secondary">
          While the culture grows you can send a preliminary report, e.g. the Gram stain. The final
          report replaces it.
        </p>
      )}
      {allSaved && (
        <Button
          variant="link"
          pending={pending === "preliminary"}
          pendingLabel="Sending…"
          onClick={() =>
            void run(
              "preliminary",
              () => sendPreliminary(lab, sheet.sample_id),
              "Preliminary report sent. It is being made now.",
            )
          }
        >
          Send a preliminary report
        </Button>
      )}
    </section>
  );
}

/** Off to verification once every test's culture is read (the API checks it too). */
function Ready({ lab, sheet }: { lab: string; sheet: MicroSheet }) {
  const queryClient = useQueryClient();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (!["received", "in_progress"].includes(sheet.status)) {
    return sheet.status === "resulted" ? (
      <p role="status" className="text-body text-ink-secondary">
        Sent for verification. You can still save changes until a Chief Scientist releases it.
      </p>
    ) : null;
  }
  const allRead = sheet.tests.every((t) => t.version > 0 && t.work.culture.result !== "pending");

  async function send() {
    setError(null);
    setPending(true);
    try {
      await sendForVerification(lab, sheet.sample_id);
      await queryClient.invalidateQueries({ queryKey: sheetKeys.sheet(lab, sheet.sample_id) });
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPending(false);
    }
  }

  return (
    <div className="flex flex-col items-start gap-2 border-t border-hairline pt-6">
      <FormError message={error} />
      <p className="text-body text-ink-secondary">
        {allRead
          ? "Every culture is read. Send it to a Chief Scientist to verify."
          : "Save each test with its culture read to send it for verification."}
      </p>
      <Button
        variant="link"
        disabled={!allRead}
        pending={pending}
        pendingLabel="Sending…"
        onClick={() => void send()}
      >
        Send for verification
      </Button>
    </div>
  );
}
