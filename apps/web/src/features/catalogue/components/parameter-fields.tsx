"use client";

import type { FieldErrors, UseFormRegister } from "react-hook-form";

import { Select } from "@/components/ui/choice";
import { Field, FieldRow, Input } from "@/components/ui/field";

import type { ParameterRow } from "../schemas";

type Errors = FieldErrors<ParameterRow> | undefined;

/**
 * One result field's settings (decision 032). A number has a unit and decimals; a
 * choice lists its answers; free text has neither. Shared by "Add a test" and
 * "Add a result field".
 */
export function ParameterFields({
  register,
  prefix,
  valueType,
  errors,
}: {
  // The form's own register, narrowed to the paths this block uses.
  register: UseFormRegister<Record<string, unknown>>;
  prefix: string;
  valueType: ParameterRow["value_type"];
  errors: Errors;
}) {
  const name = (field: keyof ParameterRow) => `${prefix}${field}`;
  return (
    <div className="flex flex-col gap-4">
      <FieldRow columns={3}>
        <Field label="Code" hint="Short, e.g. HB." error={errors?.code?.message}>
          <Input mono autoCapitalize="characters" spellCheck={false} {...register(name("code"))} />
        </Field>
        <Field label="Name" error={errors?.name?.message}>
          <Input autoComplete="off" {...register(name("name"))} />
        </Field>
        <Field label="Result is">
          <Select {...register(name("value_type"))}>
            <option value="numeric">A number</option>
            <option value="text">Free text</option>
            <option value="choice">One of a list</option>
          </Select>
        </Field>
      </FieldRow>
      {valueType === "numeric" && (
        <FieldRow columns={3}>
          <Field label="Unit" optional error={errors?.unit?.message}>
            <Input
              autoComplete="off"
              spellCheck={false}
              placeholder="e.g. g/dL"
              {...register(name("unit"))}
            />
          </Field>
          <Field label="Decimal places" error={errors?.decimals?.message}>
            <Input inputMode="numeric" mono {...register(name("decimals"))} />
          </Field>
        </FieldRow>
      )}
      {valueType === "choice" && (
        <Field
          label="Answers"
          hint="Separated by commas, e.g. A+, A-, B+, B-, AB+, AB-, O+, O-"
          error={errors?.choices?.message}
        >
          <Input autoComplete="off" spellCheck={false} {...register(name("choices"))} />
        </Field>
      )}
    </div>
  );
}
