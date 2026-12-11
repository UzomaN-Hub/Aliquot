"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Select } from "@/components/ui/choice";
import { Field, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { useSessionStore } from "@/stores/session";

import { useLanding, useRemoveBackground, useUpdateLanding, useUploadBackground } from "../queries";
import { landingFormSchema, type Landing, type LandingForm } from "../schemas";

const templates = [
  ["classic", "Classic: the picture behind the lab's name"],
  ["split", "Split: words on the left, the picture on the right"],
  ["simple", "Simple: a picture band on top, then one column"],
] as const;

/**
 * The lab's public landing page (decision 055): what anyone sees at the lab's address,
 * with the Sign in button for staff. Every lab has one from the day it joins; the
 * Manager picks a template and writes a few lines. Plain text only.
 */
export function LandingEditor() {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const landing = useLanding(lab);

  if (landing.isPending) {
    return (
      <SkeletonGroup label="Loading the landing page">
        <div className="flex max-w-2xl flex-col gap-4">
          <Skeleton className="h-10 w-64" />
          {Array.from({ length: 5 }, (_, i) => (
            <Skeleton key={i} className="h-16 w-full" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (landing.isError) return <FormError message={landing.error.message} />;
  return (
    <div className="flex max-w-3xl flex-col gap-12">
      <header className="flex flex-col gap-2">
        <Link href={`/l/${lab}/settings`} className="text-body text-ink-secondary hover:text-ink">
          ← Settings
        </Link>
        <h1 className="text-title font-medium">Landing page</h1>
        <p className="text-body text-ink-secondary">
          What anyone sees at <span className="font-mono">/l/{landing.data.slug}</span>: your lab in
          a few words, and the Sign in button for your staff. Changes show there within 5 minutes.{" "}
          <a
            href={`/l/${landing.data.slug}`}
            target="_blank"
            rel="noopener"
            className="font-medium text-ink underline underline-offset-4"
          >
            View the page (opens in a new tab)
          </a>
        </p>
      </header>
      <Picture lab={lab} landing={landing.data} />
      <Words lab={lab} landing={landing.data} />
    </div>
  );
}

function Picture({ lab, landing }: { lab: string; landing: Landing }) {
  const upload = useUploadBackground(lab);
  const remove = useRemoveBackground(lab);
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState<string | null>(null);

  async function choose(file: File | undefined) {
    if (!file) return;
    setError(null);
    try {
      await upload.mutateAsync(file);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
    if (input.current) input.current.value = "";
  }

  return (
    <section aria-labelledby="picture-heading" className="flex flex-col gap-4">
      <h2 id="picture-heading" className="text-body-lg font-semibold">
        Picture
      </h2>
      <p className="text-body text-ink-secondary">
        A photo of your lab or building. PNG or JPEG, up to 3 MB; wide photos work best. Without
        one, the page uses your lab&apos;s colours.
      </p>
      <FormError message={error} />
      <div className="flex flex-wrap items-center gap-6">
        {landing.background_version ? (
          /* eslint-disable-next-line @next/next/no-img-element -- a public image from our API */
          <img
            src={`/api/v1/labs/${landing.slug}/background?v=${landing.background_version}`}
            alt="Your landing page picture"
            className="h-24 w-40 rounded-sm border border-hairline object-cover"
          />
        ) : (
          <p className="text-body text-ink-muted">No picture yet.</p>
        )}
        <input
          ref={input}
          type="file"
          accept="image/png,image/jpeg"
          className="sr-only"
          aria-label="Picture file"
          onChange={(event) => void choose(event.target.files?.[0])}
        />
        <Button
          variant="link"
          pending={upload.isPending}
          pendingLabel="Uploading…"
          onClick={() => input.current?.click()}
        >
          {landing.background_version ? "Replace picture" : "Upload picture"}
        </Button>
        {landing.background_version && (
          <Button
            variant="link"
            pending={remove.isPending}
            pendingLabel="Removing…"
            onClick={() => void remove.mutateAsync()}
          >
            Remove
          </Button>
        )}
      </div>
    </section>
  );
}

function Words({ lab, landing }: { lab: string; landing: Landing }) {
  const update = useUpdateLanding(lab);
  const [saved, setSaved] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isDirty },
    reset,
  } = useForm<LandingForm>({
    resolver: zodResolver(landingFormSchema),
    defaultValues: {
      template: landing.template,
      statement: landing.statement ?? "",
      about: landing.about ?? "",
      mission: landing.mission ?? "",
      vision: landing.vision ?? "",
    },
  });

  async function onSubmit(values: LandingForm) {
    setSaved(false);
    setFormError(null);
    try {
      await update.mutateAsync(values);
      reset(values);
      setSaved(true);
    } catch (failure) {
      setFormError(toApiError(failure).message);
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
      <section aria-labelledby="words-heading" className="flex flex-col gap-4">
        <h2 id="words-heading" className="text-body-lg font-semibold">
          Layout and words
        </h2>
        <FormError message={formError} />
        <Field label="Layout" error={errors.template?.message}>
          <Select {...register("template")}>
            {templates.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        <Field
          label="Statement"
          hint="One line under your name, e.g. Accurate results, on time."
          error={errors.statement?.message}
        >
          <Textarea rows={2} {...register("statement")} />
        </Field>
        <Field
          label="About the lab"
          hint="Who you are and what you test. Leave blank to hide."
          error={errors.about?.message}
        >
          <Textarea rows={5} {...register("about")} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Mission" hint="Leave blank to hide." error={errors.mission?.message}>
            <Textarea rows={4} {...register("mission")} />
          </Field>
          <Field label="Vision" hint="Leave blank to hide." error={errors.vision?.message}>
            <Textarea rows={4} {...register("vision")} />
          </Field>
        </div>
      </section>
      <div className="flex items-center gap-6 border-t border-hairline pt-6">
        <Button type="submit" size="lg" pending={update.isPending} pendingLabel="Saving…">
          Save landing page
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {saved && !isDirty ? "Saved. Your page shows it within 5 minutes." : ""}
        </span>
      </div>
    </form>
  );
}
