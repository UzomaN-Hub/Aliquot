"use client";

import Link from "next/link";
import { useState, type FormEvent } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox, Select } from "@/components/ui/choice";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { useSessionStore } from "@/stores/session";

import {
  addAntibiotic,
  addOrganism,
  loadDefaultLists,
  savePanel,
  updateAntibiotic,
  updateOrganism,
} from "../api";
import { useListChange, useMicroLists } from "../queries";
import {
  gramLabels,
  gramValues,
  nameField,
  type Antibiotic,
  type Gram,
  type MicroLists,
  type Panel,
} from "../schemas";

/**
 * Organisms and antibiotics (PAGES 31, decision 056): the lab's own lists, used at the
 * microbiology bench. The Manager adds, renames and retires; scientists read. Nothing
 * is deleted: a retired organism may already be on a released report.
 */
export function MicroListsPage() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const isManager = session?.user.roles.includes("manager") ?? false;
  const lists = useMicroLists(lab);
  const load = useListChange(lab, () => loadDefaultLists(lab));
  const [error, setError] = useState<string | null>(null);

  const empty =
    lists.isSuccess &&
    lists.data.organisms.length + lists.data.antibiotics.length + lists.data.panels.length === 0;

  return (
    <div className="flex max-w-4xl flex-col gap-12">
      <header className="flex flex-col gap-2">
        <Link href={`/l/${lab}/catalogue`} className="text-body text-ink-secondary hover:text-ink">
          ← Catalogue
        </Link>
        <h1 className="text-title font-medium">Organisms and antibiotics</h1>
        <p className="text-body text-ink-secondary">
          Your lab&apos;s own lists for the microbiology bench. Retire what you no longer use:
          reports that already name it keep it.
        </p>
      </header>

      {lists.isPending ? (
        <SkeletonGroup label="Loading the lists">
          <div className="flex flex-col gap-2">
            {Array.from({ length: 6 }, (_, i) => (
              <Skeleton key={i} className="h-10 w-full" />
            ))}
          </div>
        </SkeletonGroup>
      ) : lists.isError ? (
        <FormError message={lists.error.message} />
      ) : empty ? (
        <EmptyState
          message={
            isManager
              ? "No organisms or antibiotics yet. Start from the defaults, then make them your own."
              : "No organisms or antibiotics yet. Your Manager sets these up."
          }
          action={
            isManager && (
              <div className="flex flex-col items-start gap-2">
                <FormError message={error} />
                <Button
                  pending={load.isPending}
                  pendingLabel="Loading…"
                  onClick={() => {
                    setError(null);
                    load.mutateAsync(undefined).catch((e) => setError(toApiError(e).message));
                  }}
                >
                  Load the default lists
                </Button>
              </div>
            )
          }
        />
      ) : (
        <>
          <Organisms lab={lab} lists={lists.data} isManager={isManager} />
          <Antibiotics lab={lab} lists={lists.data} isManager={isManager} />
          <Panels lab={lab} lists={lists.data} isManager={isManager} />
        </>
      )}
    </div>
  );
}

type Props = { lab: string; lists: MicroLists; isManager: boolean };

function Organisms({ lab, lists, isManager }: Props) {
  const change = useListChange(lab, ({ id, active }: { id: string; active: boolean }) =>
    updateOrganism(lab, id, { active }),
  );
  return (
    <section aria-labelledby="organisms-heading" className="flex flex-col gap-4">
      <h2 id="organisms-heading" className="text-body-lg font-semibold">
        Organisms ({lists.organisms.filter((o) => o.active).length} in use)
      </h2>
      <table className="w-full text-body">
        <thead>
          <tr className="border-b border-hairline text-left text-caption text-ink-muted">
            <th className="py-2 pr-6 font-normal">Name</th>
            <th className="py-2 pr-6 font-normal">Gram reaction</th>
            <th className="py-2 font-normal">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {lists.organisms.map((o) => (
            <tr key={o.id} className="border-b border-hairline">
              <td className={`py-2 pr-6 italic ${o.active ? "" : "text-ink-muted"}`}>
                {o.name}
                {!o.active && <span className="not-italic"> (retired)</span>}
              </td>
              <td className="py-2 pr-6 text-ink-secondary">{gramLabels[o.gram]}</td>
              <td className="py-2 text-right">
                {isManager && (
                  <Button
                    variant="link"
                    pending={change.isPending && change.variables?.id === o.id}
                    pendingLabel="Saving…"
                    onClick={() => void change.mutateAsync({ id: o.id, active: !o.active })}
                  >
                    {o.active ? "Retire" : "Use again"}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {isManager && <AddOrganism lab={lab} />}
    </section>
  );
}

function AddOrganism({ lab }: { lab: string }) {
  const add = useListChange(lab, (body: { name: string; gram: Gram }) => addOrganism(lab, body));
  const [name, setName] = useState("");
  const [gram, setGram] = useState<Gram>("neg");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const checked = nameField.safeParse(name);
    if (!checked.success) return setError(checked.error.issues[0]?.message ?? "Check the name.");
    try {
      await add.mutateAsync({ name: checked.data, gram });
      setName("");
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-wrap items-end gap-4">
      <Field label="New organism" error={error ?? undefined} className="min-w-64 flex-1">
        <Input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="Gram reaction">
        <Select value={gram} onChange={(e) => setGram(e.target.value as Gram)}>
          {gramValues.map((g) => (
            <option key={g} value={g}>
              {gramLabels[g]}
            </option>
          ))}
        </Select>
      </Field>
      <Button type="submit" variant="link" pending={add.isPending} pendingLabel="Adding…">
        Add organism
      </Button>
    </form>
  );
}

function Antibiotics({ lab, lists, isManager }: Props) {
  const change = useListChange(lab, ({ id, active }: { id: string; active: boolean }) =>
    updateAntibiotic(lab, id, { active }),
  );
  return (
    <section aria-labelledby="antibiotics-heading" className="flex flex-col gap-4">
      <h2 id="antibiotics-heading" className="text-body-lg font-semibold">
        Antibiotics ({lists.antibiotics.filter((a) => a.active).length} in use)
      </h2>
      <table className="w-full text-body">
        <thead>
          <tr className="border-b border-hairline text-left text-caption text-ink-muted">
            <th className="py-2 pr-6 font-normal">Name</th>
            <th className="py-2 pr-6 font-normal">Class</th>
            <th className="py-2 font-normal">
              <span className="sr-only">Actions</span>
            </th>
          </tr>
        </thead>
        <tbody>
          {lists.antibiotics.map((a) => (
            <tr key={a.id} className="border-b border-hairline">
              <td className={`py-2 pr-6 ${a.active ? "" : "text-ink-muted"}`}>
                {a.name}
                {!a.active && " (retired)"}
              </td>
              <td className="py-2 pr-6 text-ink-secondary">{a.drug_class}</td>
              <td className="py-2 text-right">
                {isManager && (
                  <Button
                    variant="link"
                    pending={change.isPending && change.variables?.id === a.id}
                    pendingLabel="Saving…"
                    onClick={() => void change.mutateAsync({ id: a.id, active: !a.active })}
                  >
                    {a.active ? "Retire" : "Use again"}
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {isManager && <AddAntibiotic lab={lab} />}
    </section>
  );
}

function AddAntibiotic({ lab }: { lab: string }) {
  const add = useListChange(lab, (body: { name: string; drug_class: string }) =>
    addAntibiotic(lab, body),
  );
  const [name, setName] = useState("");
  const [drugClass, setDrugClass] = useState("");
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const checkedName = nameField.safeParse(name);
    const checkedClass = nameField.safeParse(drugClass);
    if (!checkedName.success || !checkedClass.success) {
      return setError("Enter the antibiotic's name and its class.");
    }
    try {
      await add.mutateAsync({ name: checkedName.data, drug_class: checkedClass.data });
      setName("");
      setDrugClass("");
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <form noValidate onSubmit={(e) => void submit(e)} className="flex flex-wrap items-end gap-4">
      <Field label="New antibiotic" error={error ?? undefined} className="min-w-56 flex-1">
        <Input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <Field label="Class" hint="e.g. Cephalosporins" className="min-w-48">
        <Input value={drugClass} onChange={(e) => setDrugClass(e.target.value)} />
      </Field>
      <Button type="submit" variant="link" pending={add.isPending} pendingLabel="Adding…">
        Add antibiotic
      </Button>
    </form>
  );
}

function Panels({ lab, lists, isManager }: Props) {
  const [editing, setEditing] = useState<Panel | "new" | null>(null);
  const names = new Map(lists.antibiotics.map((a) => [a.id, a.name]));
  return (
    <section aria-labelledby="panels-heading" className="flex flex-col gap-4">
      <h2 id="panels-heading" className="text-body-lg font-semibold">
        Antibiotic panels
      </h2>
      <p className="text-body text-ink-secondary">
        The antibiotics tested together against one isolate. The bench picks a panel; each
        antibiotic in it gets a line for S, I or R.
      </p>
      <ul className="flex flex-col divide-y divide-hairline border-y border-hairline">
        {lists.panels.map((panel) => (
          <li key={panel.id} aria-label={panel.name} className="flex flex-col gap-2 py-3">
            <div className="flex flex-wrap items-baseline justify-between gap-4">
              <span className={`font-medium ${panel.active ? "" : "text-ink-muted"}`}>
                {panel.name}
                {!panel.active && " (retired)"}
              </span>
              {isManager && editing === null && (
                <Button variant="link" onClick={() => setEditing(panel)}>
                  Edit
                </Button>
              )}
            </div>
            <span className="text-caption text-ink-secondary">
              {panel.antibiotic_ids.map((id) => names.get(id)).join(", ")}
            </span>
            {editing !== null && editing !== "new" && editing.id === panel.id && (
              <PanelEditor
                lab={lab}
                antibiotics={lists.antibiotics}
                panel={panel}
                onDone={() => setEditing(null)}
              />
            )}
          </li>
        ))}
      </ul>
      {isManager &&
        (editing === "new" ? (
          <PanelEditor
            lab={lab}
            antibiotics={lists.antibiotics}
            panel={null}
            onDone={() => setEditing(null)}
          />
        ) : (
          editing === null && (
            <div>
              <Button variant="link" onClick={() => setEditing("new")}>
                Add a panel
              </Button>
            </div>
          )
        ))}
    </section>
  );
}

function PanelEditor({
  lab,
  antibiotics,
  panel,
  onDone,
}: {
  lab: string;
  antibiotics: Antibiotic[];
  panel: Panel | null;
  onDone: () => void;
}) {
  const save = useListChange(
    lab,
    (body: { name: string; antibiotic_ids: string[]; active: boolean }) =>
      savePanel(lab, panel?.id ?? null, body),
  );
  const [name, setName] = useState(panel?.name ?? "");
  const [active, setActive] = useState(panel?.active ?? true);
  // Kept in the order they were ticked: that's the order the bench reads them.
  const [chosen, setChosen] = useState<string[]>(panel?.antibiotic_ids ?? []);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError(null);
    const checked = nameField.safeParse(name);
    if (!checked.success) return setError(checked.error.issues[0]?.message ?? "Check the name.");
    if (chosen.length === 0) return setError("Tick at least one antibiotic.");
    try {
      await save.mutateAsync({ name: checked.data, antibiotic_ids: chosen, active });
      onDone();
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  const choices = antibiotics.filter((a) => a.active || chosen.includes(a.id));
  return (
    <form
      noValidate
      onSubmit={(e) => void submit(e)}
      aria-label={panel ? `Edit ${panel.name}` : "New panel"}
      className="flex flex-col gap-4 rounded-panel border border-hairline p-4"
    >
      <FormError message={error} />
      <Field label="Panel name" hint="e.g. Urine, Gram-negative">
        <Input value={name} onChange={(e) => setName(e.target.value)} />
      </Field>
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-body font-medium">Antibiotics, in bench order</legend>
        <div className="grid gap-x-6 sm:grid-cols-2">
          {choices.map((a) => (
            <Checkbox
              key={a.id}
              label={a.name}
              hint={a.drug_class}
              checked={chosen.includes(a.id)}
              onChange={(e) =>
                setChosen(e.target.checked ? [...chosen, a.id] : chosen.filter((id) => id !== a.id))
              }
            />
          ))}
        </div>
      </fieldset>
      {panel && (
        <Checkbox
          label="In use"
          hint="Retired panels stay on reports that used them."
          checked={active}
          onChange={(e) => setActive(e.target.checked)}
        />
      )}
      <div className="flex gap-6">
        <Button type="submit" variant="link" pending={save.isPending} pendingLabel="Saving…">
          Save panel
        </Button>
        <Button variant="link" onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
}
