"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useFieldArray, useForm, useWatch, type UseFormRegister } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, FieldRow, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { useAssignableSections } from "@/features/staff/queries";
import { toApiError } from "@/lib/api/client";
import { sectionLabels } from "@/lib/format/labels";
import { nairaToKobo } from "@/lib/format/money";
import { useSessionStore } from "@/stores/session";

import { newIdempotencyKey, useAddTest, useSpecimens } from "../queries";
import {
  addTestSchema,
  emptyParameterRow,
  toParameterBody,
  type AddTestBody,
  type AddTestForm,
} from "../schemas";
import { ParameterFields } from "./parameter-fields";

/**
 * Add a test the lab runs (decision 032): any section the lab has switched on, its
 * specimen, turnaround, price and result fields. Ranges come next, in the editor.
 */
export function AddTest() {
  const router = useRouter();
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const sections = useAssignableSections(lab);
  const specimens = useSpecimens(lab);
  const add = useAddTest(lab);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    control,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<AddTestForm>({
    resolver: zodResolver(addTestSchema),
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: {
      section: "",
      code: "",
      name: "",
      specimen: "",
      specimen_name: "",
      specimen_container: "",
      tat_minutes: "",
      price: "",
      parameters: [emptyParameterRow],
    },
  });
  const rows = useFieldArray({ control, name: "parameters" });
  const specimen = useWatch({ control, name: "specimen" });
  const parameters = useWatch({ control, name: "parameters" });

  async function onSubmit(values: AddTestForm) {
    setFormError(null);
    const price = values.price ? nairaToKobo(values.price) : null;
    const body: AddTestBody = {
      section: values.section as AddTestBody["section"],
      code: values.code,
      name: values.name,
      tat_minutes: Number(values.tat_minutes),
      ...(price !== null && { price_kobo: price }),
      ...(values.specimen === "new"
        ? { new_specimen: { name: values.specimen_name, container: values.specimen_container } }
        : { specimen_type_id: values.specimen }),
      parameters: values.parameters.map(toParameterBody),
    };
    try {
      const test = await add.mutateAsync({ body, key: newIdempotencyKey() });
      router.push(`/l/${lab}/catalogue/${test.id}`);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.field === "code" || apiError.field === "section") {
        setError(apiError.field, { message: apiError.message });
      } else {
        setFormError(apiError.message);
      }
    }
  }

  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <Link href={`/l/${lab}/catalogue`} className="text-body text-ink-muted hover:text-ink">
          ← Catalogue
        </Link>
        <h1 className="text-display font-medium">Add a test</h1>
        <p className="text-body text-ink-secondary">
          Any test your lab runs. After saving, set its reference ranges in the editor.
        </p>
      </div>

      <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-8">
        <FormError message={formError} />
        <FieldRow>
          <Field label="Section" error={errors.section?.message}>
            <Select {...register("section")}>
              <option value="">Choose…</option>
              {(sections.data ?? []).map((section) => (
                <option key={section} value={section}>
                  {sectionLabels[section]}
                </option>
              ))}
            </Select>
          </Field>
          <Field label="Code" hint="Short, e.g. FBC." error={errors.code?.message}>
            <Input mono autoCapitalize="characters" spellCheck={false} {...register("code")} />
          </Field>
        </FieldRow>
        <Field label="Name" error={errors.name?.message}>
          <Input autoComplete="off" {...register("name")} />
        </Field>
        <FieldRow>
          <Field label="Specimen" error={errors.specimen?.message}>
            <Select {...register("specimen")}>
              <option value="">Choose…</option>
              {(specimens.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} ({s.container})
                </option>
              ))}
              <option value="new">A new specimen type…</option>
            </Select>
          </Field>
          <Field label="Turnaround (minutes)" error={errors.tat_minutes?.message}>
            <Input inputMode="numeric" mono {...register("tat_minutes")} />
          </Field>
        </FieldRow>
        {specimen === "new" && (
          <FieldRow>
            <Field
              label="Specimen name"
              hint="e.g. Whole blood"
              error={errors.specimen_name?.message}
            >
              <Input autoComplete="off" {...register("specimen_name")} />
            </Field>
            <Field
              label="Container"
              hint="What the tube contains, e.g. EDTA tube (not the cap colour)"
              error={errors.specimen_container?.message}
            >
              <Input autoComplete="off" {...register("specimen_container")} />
            </Field>
          </FieldRow>
        )}
        <FieldRow>
          <Field
            label="Price (₦)"
            optional
            hint="Front desk can only request it once it has a price."
            error={errors.price?.message}
          >
            <Input inputMode="decimal" mono {...register("price")} />
          </Field>
        </FieldRow>

        <section className="flex flex-col gap-4">
          <h2 className="text-title font-medium">Result fields</h2>
          <p className="text-body text-ink-secondary">
            What the bench enters: e.g. Haemoglobin in g/dL, or a blood group from a list.
          </p>
          {errors.parameters?.message && <FormError message={errors.parameters.message} />}
          {rows.fields.map((row, i) => (
            <div key={row.id} className="flex flex-col gap-3 border-t border-hairline pt-5">
              <div className="flex items-center justify-between">
                <p className="text-caption text-ink-muted">Field {i + 1}</p>
                {rows.fields.length > 1 && (
                  <Button variant="link" onClick={() => rows.remove(i)}>
                    Remove
                  </Button>
                )}
              </div>
              <ParameterFields
                register={register as unknown as UseFormRegister<Record<string, unknown>>}
                prefix={`parameters.${i}.`}
                valueType={parameters[i]?.value_type ?? "numeric"}
                errors={errors.parameters?.[i]}
              />
            </div>
          ))}
          <Button
            variant="link"
            className="self-start"
            onClick={() => rows.append(emptyParameterRow)}
          >
            Add another result field
          </Button>
        </section>

        <div className="flex items-center gap-6 border-t border-hairline pt-8">
          <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Adding…">
            Add test
          </Button>
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/catalogue`}>Cancel</Link>
          </Button>
        </div>
      </form>
    </div>
  );
}
