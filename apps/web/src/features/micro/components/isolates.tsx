"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";

import { useMicroLists } from "../queries";
import { gramLabels, type Isolate, type MicroLists, type Susceptibility } from "../schemas";

const MAX_ISOLATES = 4;

const resultLabels = {
  S: "S, sensitive",
  I: "I, intermediate",
  R: "R, resistant",
} as const;

/**
 * Organisms grown and their sensitivities (decision 058). Organisms and antibiotics come
 * from the lab's own lists; a panel fills in its antibiotics in bench order; each is
 * read S, I or R (letters always shown, never colour alone).
 */
export function Isolates({
  lab,
  isolates,
  disabled,
  onChange,
}: {
  lab: string;
  isolates: Isolate[];
  disabled: boolean;
  onChange: (next: Isolate[]) => void;
}) {
  const lists = useMicroLists(lab);
  if (lists.isPending) return <p className="text-body text-ink-muted">Loading your lists…</p>;
  if (lists.isError) return <FormError message={lists.error.message} />;
  const organisms = lists.data.organisms.filter((o) => o.active);
  if (organisms.length === 0) {
    return (
      <p className="text-body text-ink-secondary">
        Your lab has no organisms in its list yet. Ask your Manager to load them (Catalogue →
        Organisms and antibiotics).
      </p>
    );
  }

  const replace = (index: number, next: Isolate) =>
    onChange(isolates.map((isolate, i) => (i === index ? next : isolate)));

  return (
    <div className="flex flex-col gap-8">
      {isolates.length === 0 && (
        <p className="text-body text-ink-muted">No organism recorded yet.</p>
      )}
      {isolates.map((isolate, index) => (
        <IsolateEditor
          key={index}
          number={index + 1}
          lists={lists.data}
          isolate={isolate}
          disabled={disabled}
          onChange={(next) => replace(index, next)}
          onRemove={() => onChange(isolates.filter((_, i) => i !== index))}
        />
      ))}
      {!disabled && isolates.length < MAX_ISOLATES && (
        <div>
          <Button
            variant="link"
            onClick={() =>
              onChange([
                ...isolates,
                {
                  organism_id: organisms[0]!.id,
                  organism: organisms[0]!.name,
                  gram: organisms[0]!.gram,
                  growth: "heavy",
                  colony_count: null,
                  panel: null,
                  susceptibilities: [],
                },
              ])
            }
          >
            Add an organism
          </Button>
        </div>
      )}
    </div>
  );
}

function IsolateEditor({
  number,
  lists,
  isolate,
  disabled,
  onChange,
  onRemove,
}: {
  number: number;
  lists: MicroLists;
  isolate: Isolate;
  disabled: boolean;
  onChange: (next: Isolate) => void;
  onRemove: () => void;
}) {
  const [panelId, setPanelId] = useState("");
  const names = new Map(lists.antibiotics.map((a) => [a.id, a.name]));
  const organisms = lists.organisms.filter((o) => o.active || o.id === isolate.organism_id);
  const listed = new Set(isolate.susceptibilities.map((s) => s.antibiotic_id));
  const addable = lists.antibiotics.filter((a) => a.active && !listed.has(a.id));
  const panels = lists.panels.filter((p) => p.active);

  const line = (antibioticId: string): Susceptibility => ({
    antibiotic_id: antibioticId,
    antibiotic: names.get(antibioticId) ?? "",
    result: null,
    zone_mm: null,
    mic: null,
  });

  function usePanel() {
    const panel = panels.find((p) => p.id === panelId);
    if (!panel) return;
    // Keep any reading already made for an antibiotic that's also in the panel.
    const kept = new Map(isolate.susceptibilities.map((s) => [s.antibiotic_id, s]));
    onChange({
      ...isolate,
      panel: panel.name,
      susceptibilities: panel.antibiotic_ids.map((id) => kept.get(id) ?? line(id)),
    });
  }

  const setLine = (index: number, change: Partial<Susceptibility>) =>
    onChange({
      ...isolate,
      susceptibilities: isolate.susceptibilities.map((s, i) =>
        i === index ? { ...s, ...change } : s,
      ),
    });

  return (
    <section
      aria-label={`Organism ${number}`}
      className="flex flex-col gap-4 rounded-panel border border-hairline p-4"
    >
      <div className="flex flex-wrap items-end gap-4">
        <Field label={`Organism ${number}`} className="min-w-64 flex-1">
          <Select
            disabled={disabled}
            value={isolate.organism_id}
            onChange={(e) => {
              const picked = lists.organisms.find((o) => o.id === e.target.value);
              if (picked) {
                onChange({
                  ...isolate,
                  organism_id: picked.id,
                  organism: picked.name,
                  gram: picked.gram,
                });
              }
            }}
          >
            {(["neg", "pos", "n/a"] as const).map((gram) => {
              const group = organisms.filter((o) => o.gram === gram);
              return group.length === 0 ? null : (
                <optgroup key={gram} label={gramLabels[gram]}>
                  {group.map((o) => (
                    <option key={o.id} value={o.id}>
                      {o.name}
                    </option>
                  ))}
                </optgroup>
              );
            })}
          </Select>
        </Field>
        <Field label={`Growth ${number}`}>
          <Select
            disabled={disabled}
            value={isolate.growth}
            onChange={(e) => onChange({ ...isolate, growth: e.target.value as Isolate["growth"] })}
          >
            <option value="scanty">Scanty</option>
            <option value="light">Light</option>
            <option value="moderate">Moderate</option>
            <option value="heavy">Heavy</option>
          </Select>
        </Field>
        <Field label={`Colony count ${number}`} hint="e.g. >10^5 CFU/mL">
          <Input
            maxLength={40}
            disabled={disabled}
            value={isolate.colony_count ?? ""}
            onChange={(e) => onChange({ ...isolate, colony_count: e.target.value || null })}
          />
        </Field>
        {!disabled && (
          <Button variant="link" onClick={onRemove}>
            Remove organism
          </Button>
        )}
      </div>

      {!disabled && panels.length > 0 && (
        <div className="flex flex-wrap items-end gap-4">
          <Field label={`Antibiotic panel ${number}`}>
            <Select value={panelId} onChange={(e) => setPanelId(e.target.value)}>
              <option value="">Choose a panel</option>
              {panels.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </Select>
          </Field>
          <Button variant="link" disabled={!panelId} onClick={usePanel}>
            Use this panel
          </Button>
        </div>
      )}

      {isolate.susceptibilities.length > 0 && (
        <table className="w-full text-body">
          <caption className="sr-only">Sensitivities for organism {number}</caption>
          <thead>
            <tr className="border-b border-hairline text-left text-caption text-ink-muted">
              <th className="py-2 pr-4 font-normal">Antibiotic</th>
              <th className="py-2 pr-4 font-normal">Result</th>
              <th className="py-2 pr-4 font-normal">Zone (mm)</th>
              <th className="py-2 font-normal">
                <span className="sr-only">Actions</span>
              </th>
            </tr>
          </thead>
          <tbody>
            {isolate.susceptibilities.map((s, index) => {
              const name = names.get(s.antibiotic_id) ?? s.antibiotic;
              return (
                <tr key={s.antibiotic_id} className="border-b border-hairline">
                  <td className="py-1.5 pr-4">{name}</td>
                  <td className="py-1.5 pr-4">
                    <Field label={`${name} result`} hideLabel>
                      <Select
                        disabled={disabled}
                        value={s.result ?? ""}
                        onChange={(e) =>
                          setLine(index, {
                            result: (e.target.value || null) as Susceptibility["result"],
                          })
                        }
                        className={`font-mono ${s.result === "R" ? "font-semibold text-eosin-text" : ""}`}
                      >
                        <option value="">Not read</option>
                        {(["S", "I", "R"] as const).map((r) => (
                          <option key={r} value={r}>
                            {resultLabels[r]}
                          </option>
                        ))}
                      </Select>
                    </Field>
                  </td>
                  <td className="py-1.5 pr-4">
                    <Field label={`${name} zone in mm`} hideLabel className="w-24">
                      <Input
                        mono
                        inputMode="numeric"
                        disabled={disabled}
                        value={s.zone_mm ?? ""}
                        onChange={(e) => {
                          const mm = e.target.value.replace(/\D/g, "").slice(0, 2);
                          setLine(index, { zone_mm: mm ? Number(mm) : null });
                        }}
                      />
                    </Field>
                  </td>
                  <td className="py-1.5 text-right">
                    {!disabled && (
                      <Button
                        variant="link"
                        onClick={() =>
                          onChange({
                            ...isolate,
                            susceptibilities: isolate.susceptibilities.filter(
                              (_, i) => i !== index,
                            ),
                          })
                        }
                      >
                        Remove
                      </Button>
                    )}
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      )}

      {!disabled && addable.length > 0 && (
        <Field label={`Add an antibiotic to organism ${number}`} className="max-w-sm">
          <Select
            value=""
            onChange={(e) => {
              if (e.target.value) {
                onChange({
                  ...isolate,
                  susceptibilities: [...isolate.susceptibilities, line(e.target.value)],
                });
              }
            }}
          >
            <option value="">Choose an antibiotic</option>
            {addable.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </Select>
        </Field>
      )}
    </section>
  );
}
