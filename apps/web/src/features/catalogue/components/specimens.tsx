"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { toApiError } from "@/lib/api/client";

import { useSpecimens, useUpdateSpecimen } from "../queries";
import type { Specimen } from "../schemas";

/**
 * Specimens and the containers they're collected in (decision 048), as the lab's own
 * tubes are labelled. Named by what the tube contains, never by cap colour: colours
 * differ between makers. Labels print the container's name.
 */
export function Specimens({ lab, isManager }: { lab: string; isManager: boolean }) {
  const specimens = useSpecimens(lab);
  const [editing, setEditing] = useState<Specimen | null>(null);
  if (!specimens.data || specimens.data.length === 0) return null;
  return (
    <section aria-labelledby="specimens-heading" className="flex flex-col gap-3">
      <h2 id="specimens-heading" className="text-title font-medium">
        Specimens and containers
      </h2>
      <p className="max-w-2xl text-body text-ink-secondary">
        Printed on every label. Name containers by what they contain (e.g. &quot;K2 EDTA
        tube&quot;), not by cap colour: colours differ between suppliers.
      </p>
      <ul className="flex max-w-3xl flex-col divide-y divide-hairline border-y border-hairline">
        {specimens.data.map((s) => (
          <li key={s.id} className="flex flex-wrap items-baseline gap-x-6 gap-y-1 py-2.5">
            <span className="min-w-48 font-medium">{s.name}</span>
            <span className="flex-1 text-ink-secondary">{s.container}</span>
            {isManager && (
              <Button variant="link" onClick={() => setEditing(s)}>
                Rename
              </Button>
            )}
          </li>
        ))}
      </ul>
      {editing && <RenameDialog lab={lab} specimen={editing} onClose={() => setEditing(null)} />}
    </section>
  );
}

function RenameDialog({
  lab,
  specimen,
  onClose,
}: {
  lab: string;
  specimen: Specimen;
  onClose: () => void;
}) {
  const update = useUpdateSpecimen(lab);
  const [name, setName] = useState(specimen.name);
  const [container, setContainer] = useState(specimen.container);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    if (!name.trim() || !container.trim()) {
      setError("Enter both the specimen and its container.");
      return;
    }
    try {
      await update.mutateAsync({ id: specimen.id, name: name.trim(), container: container.trim() });
      onClose();
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <Modal
      open
      onOpenChange={(open) => !open && onClose()}
      title={`Rename ${specimen.name}`}
      description="New labels use the new names. Samples already collected keep theirs."
    >
      <div className="flex flex-col gap-4">
        <FormError message={error} />
        <Field label="Specimen">
          <Input value={name} onChange={(e) => setName(e.target.value)} />
        </Field>
        <Field label="Container" hint="What the tube contains, e.g. K2 EDTA tube, 4 mL">
          <Input value={container} onChange={(e) => setContainer(e.target.value)} />
        </Field>
        <div>
          <Button
            size="lg"
            pending={update.isPending}
            pendingLabel="Saving…"
            onClick={() => void save()}
          >
            Save
          </Button>
        </div>
      </div>
    </Modal>
  );
}
