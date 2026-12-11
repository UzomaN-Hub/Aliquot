"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useRef, useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { useSessionStore } from "@/stores/session";

import { useLabSettings, useRemoveLogo, useUpdateSettings, useUploadLogo } from "../queries";
import {
  settingsFormSchema,
  type LabSettings,
  type SettingsForm,
  type Signatory,
} from "../schemas";

/**
 * Branding and lab settings (PAGES 32, decision 046). The Manager keeps what reports
 * print (contact details, logo, signatories) and how results and alerts behave (link
 * expiry, alert timing). The lab's name and address belong to the platform.
 */
export function LabSettingsPage() {
  const lab = useSessionStore((state) => state.session?.lab.slug ?? "");
  const settings = useLabSettings(lab);

  if (settings.isPending) {
    return (
      <SkeletonGroup label="Loading the lab's settings">
        <div className="flex max-w-2xl flex-col gap-4">
          <Skeleton className="h-10 w-64" />
          {Array.from({ length: 6 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </SkeletonGroup>
    );
  }
  if (settings.isError) return <FormError message={settings.error.message} />;
  return (
    <div className="flex max-w-3xl flex-col gap-12">
      <header className="flex flex-col gap-2">
        <h1 className="text-title font-medium">Settings</h1>
        <p className="text-body text-ink-secondary">
          {settings.data.name} · address <span className="font-mono">/l/{settings.data.slug}</span>{" "}
          · {settings.data.timezone}. To change the name or address, contact platform support.
        </p>
      </header>
      <Logo lab={lab} settings={settings.data} />
      <section aria-labelledby="landing-heading" className="flex flex-col gap-2">
        <h2 id="landing-heading" className="text-body-lg font-semibold">
          Landing page
        </h2>
        <p className="text-body text-ink-secondary">
          What anyone sees at your lab&apos;s address, with the Sign in button for staff: a picture,
          a statement, about, mission and vision.
        </p>
        <div>
          <Link
            href={`/l/${lab}/settings/landing`}
            className="text-body font-medium text-ink underline underline-offset-4"
          >
            Edit the landing page
          </Link>
        </div>
      </section>
      <Details lab={lab} settings={settings.data} />
      <Signatories lab={lab} settings={settings.data} />
    </div>
  );
}

function Logo({ lab, settings }: { lab: string; settings: LabSettings }) {
  const upload = useUploadLogo(lab);
  const remove = useRemoveLogo(lab);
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
    <section aria-labelledby="logo-heading" className="flex flex-col gap-4">
      <h2 id="logo-heading" className="text-body-lg font-semibold">
        Logo
      </h2>
      <p className="text-body text-ink-secondary">
        Printed on every report and shown on your sign-in page. PNG or JPEG, up to 300 KB.
      </p>
      <FormError message={error} />
      <div className="flex flex-wrap items-center gap-6">
        {settings.has_logo ? (
          /* eslint-disable-next-line @next/next/no-img-element -- a small public image from our API */
          <img
            src={`/api/v1/labs/${settings.slug}/logo?v=${settings.logo_version ?? ""}`}
            alt={`${settings.name} logo`}
            width={160}
            height={64}
            className="h-16 w-40 rounded-sm border border-hairline bg-surface-raised object-contain p-1"
          />
        ) : (
          <p className="text-body text-ink-muted">No logo yet.</p>
        )}
        <input
          ref={input}
          type="file"
          accept="image/png,image/jpeg"
          className="sr-only"
          aria-label="Logo file"
          onChange={(event) => void choose(event.target.files?.[0])}
        />
        <Button
          variant="link"
          pending={upload.isPending}
          pendingLabel="Uploading…"
          onClick={() => input.current?.click()}
        >
          {settings.has_logo ? "Replace logo" : "Upload logo"}
        </Button>
        {settings.has_logo && (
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

function Details({ lab, settings }: { lab: string; settings: LabSettings }) {
  const update = useUpdateSettings(lab);
  const [saved, setSaved] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    formState: { errors, isDirty },
    reset,
  } = useForm<SettingsForm>({
    resolver: zodResolver(settingsFormSchema),
    defaultValues: {
      legal_name: settings.legal_name ?? "",
      address: settings.address ?? "",
      phone: settings.phone ?? "",
      email: settings.email ?? "",
      link_expiry_hours: String(settings.link_expiry_hours),
      escalation_minutes: String(settings.escalation_minutes),
    },
  });

  async function onSubmit(values: SettingsForm) {
    setSaved(false);
    setFormError(null);
    try {
      await update.mutateAsync({
        ...values,
        link_expiry_hours: Number(values.link_expiry_hours),
        escalation_minutes: Number(values.escalation_minutes),
      });
      reset(values);
      setSaved(true);
    } catch (failure) {
      setFormError(toApiError(failure).message);
    }
  }

  return (
    <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
      <section aria-labelledby="details-heading" className="flex flex-col gap-4">
        <h2 id="details-heading" className="text-body-lg font-semibold">
          On every report
        </h2>
        <FormError message={formError} />
        <Field
          label="Registered name"
          hint="e.g. Tavnit Diagnostics Ltd"
          error={errors.legal_name?.message}
        >
          <Input {...register("legal_name")} />
        </Field>
        <Field label="Address" error={errors.address?.message}>
          <Textarea rows={2} {...register("address")} />
        </Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Phone"
            hint="Patients see it on their result link"
            error={errors.phone?.message}
          >
            <Input inputMode="tel" {...register("phone")} />
          </Field>
          <Field label="Email" error={errors.email?.message}>
            <Input type="email" {...register("email")} />
          </Field>
        </div>
      </section>

      <section aria-labelledby="timing-heading" className="flex flex-col gap-4">
        <h2 id="timing-heading" className="text-body-lg font-semibold">
          Results and alerts
        </h2>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field
            label="Patient link lasts (hours)"
            hint="Default 48. Between 1 and 168."
            error={errors.link_expiry_hours?.message}
          >
            <Input mono inputMode="numeric" {...register("link_expiry_hours")} />
          </Field>
          <Field
            label="Critical alert moves on after (minutes)"
            hint="Default 15. Between 5 and 120."
            error={errors.escalation_minutes?.message}
          >
            <Input mono inputMode="numeric" {...register("escalation_minutes")} />
          </Field>
        </div>
      </section>

      <div className="flex items-center gap-6 border-t border-hairline pt-6">
        <Button type="submit" size="lg" pending={update.isPending} pendingLabel="Saving…">
          Save settings
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {saved && !isDirty ? "Saved. New reports and alerts use these from now on." : ""}
        </span>
      </div>
    </form>
  );
}

function Signatories({ lab, settings }: { lab: string; settings: LabSettings }) {
  const update = useUpdateSettings(lab);
  const [rows, setRows] = useState<Signatory[]>(settings.signatories);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  function change(index: number, field: keyof Signatory, value: string) {
    setSaved(false);
    setRows(rows.map((row, i) => (i === index ? { ...row, [field]: value } : row)));
  }

  async function save() {
    setError(null);
    const kept = rows
      .map((r) => ({ name: r.name.trim(), title: r.title.trim() }))
      .filter((r) => r.name || r.title);
    if (kept.some((r) => r.name.length < 2 || r.title.length < 2)) {
      setError("Each signatory needs a name and a title.");
      return;
    }
    try {
      const after = await update.mutateAsync({ signatories: kept });
      setRows(after.signatories);
      setSaved(true);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <section aria-labelledby="sign-heading" className="flex flex-col gap-4">
      <h2 id="sign-heading" className="text-body-lg font-semibold">
        Signatories
      </h2>
      <p className="text-body text-ink-secondary">
        Up to three people printed at the foot of every report, e.g. your consultant pathologist.
        The verifying Chief Scientist is always printed as well.
      </p>
      <FormError message={error} />
      {rows.map((row, index) => (
        <div key={index} className="grid items-end gap-4 sm:grid-cols-[1fr_1fr_auto]">
          <Field label={`Signatory ${index + 1}: name`}>
            <Input value={row.name} onChange={(e) => change(index, "name", e.target.value)} />
          </Field>
          <Field label={`Signatory ${index + 1}: title`}>
            <Input value={row.title} onChange={(e) => change(index, "title", e.target.value)} />
          </Field>
          <Button variant="link" onClick={() => setRows(rows.filter((_, i) => i !== index))}>
            Remove
          </Button>
        </div>
      ))}
      <div className="flex flex-wrap items-center gap-6">
        {rows.length < 3 && (
          <Button variant="link" onClick={() => setRows([...rows, { name: "", title: "" }])}>
            Add a signatory
          </Button>
        )}
        <Button
          variant="link"
          pending={update.isPending}
          pendingLabel="Saving…"
          onClick={() => void save()}
        >
          Save signatories
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {saved ? "Saved." : ""}
        </span>
      </div>
    </section>
  );
}
