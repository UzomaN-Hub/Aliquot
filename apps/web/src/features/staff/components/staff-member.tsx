"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { OneTimeLink } from "@/components/patterns/one-time-link";
import { Button } from "@/components/ui/button";
import { Field, Input, Textarea } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDate, formatDateTime } from "@/lib/format/dates";
import { firstName, roleLabels, sectionLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import type { StaffAction } from "../api";
import {
  newIdempotencyKey,
  useAssignableSections,
  useChangeStaffAccess,
  useNewStaffInviteLink,
  useReactivateStaff,
  useStaffMember,
  useUpdateStaffMember,
} from "../queries";
import {
  SECTION_ROLES,
  cleanAssignment,
  editAccessSchema,
  reasonSchema,
  type EditAccessValues,
  type ReasonValues,
  type StaffMember as Member,
} from "../schemas";
import { AccessFields } from "./access-fields";
import { statusText } from "./staff-list";

/** A staff member's profile (PAGES.md 28): who they are, their access, what can change. */
export function StaffMember({ id }: { id: string }) {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const member = useStaffMember(lab, id);

  if (member.isPending) return <ProfileSkeleton />;
  if (member.isError) {
    const status = toApiError(member.error).status;
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-display font-medium">
          {status === 404
            ? "This staff member doesn't exist."
            : status === 403
              ? "Only a lab Manager can manage staff."
              : "We can't load this profile right now."}
        </h1>
        {status === 404 || status === 403 ? (
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/staff`}>Back to staff</Link>
          </Button>
        ) : (
          <Button variant="link" onClick={() => void member.refetch()}>
            Try again
          </Button>
        )}
      </div>
    );
  }

  const data = member.data;
  const isMe = data.id === session?.user.id;
  const timezone = session?.lab.timezone;

  return (
    <div className="flex max-w-4xl flex-col gap-10">
      <div className="flex flex-col gap-2">
        <Link href={`/l/${lab}/staff`} className="text-body text-ink-muted hover:text-ink">
          ← Staff
        </Link>
        <h1 className="text-display font-medium">
          {data.full_name}
          {isMe && <span className="ml-3 text-title text-ink-muted">(you)</span>}
        </h1>
        <p className="text-body text-ink-secondary">{statusText[data.status]}</p>
      </div>

      <dl className="stagger grid gap-x-10 gap-y-6 [--stagger-start:120ms] sm:grid-cols-2">
        <Fact label="Email" value={data.email} />
        <Fact label="Roles" value={data.roles.map((role) => roleLabels[role]).join(", ")} />
        {data.sections.length > 0 && (
          <Fact
            label="Sections"
            value={data.sections.map((section) => sectionLabels[section]).join(", ")}
          />
        )}
        <Fact label="Two-step sign-in" value={data.two_factor ? "On" : "Not set up yet"} />
        <Fact
          label="Last sign-in"
          value={data.last_login_at ? formatDateTime(data.last_login_at, timezone) : "Never"}
        />
        <Fact label="Added" value={formatDate(data.created_at, timezone)} />
      </dl>

      <div className="flex flex-wrap items-center gap-8 border-t border-hairline pt-8">
        {data.status !== "deactivated" && <EditAccess lab={lab} member={data} isMe={isMe} />}
        {isMe ? (
          <p className="basis-full text-body-lg text-ink-secondary">
            Another Manager can reset or deactivate your account; you can&apos;t do it to yourself,
            so the lab always keeps a Manager who can sign in.
          </p>
        ) : (
          <Actions lab={lab} member={data} />
        )}
      </div>
    </div>
  );
}

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="flex flex-col gap-1 border-b border-hairline pb-4">
      <dt className="text-caption text-ink-muted">{label}</dt>
      <dd className="text-body-lg">{value}</dd>
    </div>
  );
}

function Actions({ lab, member }: { lab: string; member: Member }) {
  const name = firstName(member.full_name);
  if (member.status === "invited") {
    return (
      <>
        <NewInviteLink lab={lab} member={member} />
        <ReasonAction
          lab={lab}
          member={member}
          action="deactivate"
          label="Cancel invite"
          title={`Cancel ${name}'s invite?`}
          description="Their link stops working at once. You can bring them back later with a new link."
          verb="Cancel invite"
          pendingLabel="Cancelling…"
          danger
        />
      </>
    );
  }
  if (member.status === "deactivated") return <Reactivate lab={lab} member={member} />;
  return (
    <>
      {member.two_factor && (
        <ReasonAction
          lab={lab}
          member={member}
          action="reset-2fa"
          label="Reset two-step sign-in"
          title={`Reset ${name}'s two-step sign-in?`}
          description={`For a lost or replaced phone. ${name} is signed out everywhere now, and the next sign-in shows a new QR code. Their password stays the same.`}
          verb="Reset two-step sign-in"
          pendingLabel="Resetting…"
        />
      )}
      <ReasonAction
        lab={lab}
        member={member}
        action="deactivate"
        label={`Deactivate ${name}`}
        title={`Deactivate ${name}?`}
        description={`${name} is signed out on every device at once and can't sign in again. Nothing is deleted: results ${name} entered keep their name, and the audit log keeps their history. You can reactivate them later.`}
        verb="Deactivate"
        pendingLabel="Deactivating…"
        danger
      />
    </>
  );
}

/** Name, roles and sections. New roles or sections sign them out so the change applies now. */
function EditAccess({ lab, member, isMe }: { lab: string; member: Member; isMe: boolean }) {
  const [open, setOpen] = useState(false);
  const update = useUpdateStaffMember(lab, member.id);
  const sections = useAssignableSections(lab);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    control,
    formState: { errors, isSubmitting },
  } = useForm<EditAccessValues>({
    resolver: zodResolver(editAccessSchema),
    // Errors wait for the first submit: ticking a role would otherwise "leave" the
    // empty name field and complain before anyone typed.
    mode: "onSubmit",
    reValidateMode: "onChange",
    values: { full_name: member.full_name, roles: member.roles, sections: member.sections },
  });
  const roles = useWatch({ control, name: "roles" });
  const name = firstName(member.full_name);

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setFormError(null);
    }
  }

  async function onSubmit(values: EditAccessValues) {
    setFormError(null);
    try {
      await update.mutateAsync({ changes: cleanAssignment(values), key: newIdempotencyKey() });
      close(false);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.field === "sections" || apiError.field === "full_name") {
        setError(apiError.field, { message: apiError.message });
      } else {
        setFormError(apiError.message);
      }
    }
  }

  const needsSections = roles.some((role) => SECTION_ROLES.includes(role));
  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Change name or access
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        title={`${name}'s access`}
        description={
          isMe
            ? "If you change your own roles or sections, you'll be signed out so the new access applies."
            : `If you change roles or sections, ${name} is signed out everywhere so the new access applies at once.`
        }
      >
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
          <FormError message={formError} />
          <Field label="Full name" error={errors.full_name?.message}>
            <Input autoComplete="off" {...register("full_name")} />
          </Field>
          <AccessFields
            register={register}
            errors={errors}
            roles={roles}
            available={sections.data ?? []}
          />
          {!needsSections && member.sections.length > 0 && (
            <p className="text-body text-ink-secondary">
              Their sections are removed: only Chief Scientists and Lab Scientists work in sections.
            </p>
          )}
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Saving…">
              Save changes
            </Button>
            <Button variant="link" onClick={() => close(false)}>
              Keep as is
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

/** A change to someone's access: the consequence, a reason for the audit log, a verb. */
function ReasonAction({
  lab,
  member,
  action,
  label,
  title,
  description,
  verb,
  pendingLabel,
  danger,
}: {
  lab: string;
  member: Member;
  action: StaffAction;
  label: string;
  title: string;
  description: string;
  verb: string;
  pendingLabel: string;
  danger?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const change = useChangeStaffAccess(lab, member.id);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ReasonValues>({
    resolver: zodResolver(reasonSchema),
    mode: "onSubmit",
    defaultValues: { reason: "" },
  });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setFormError(null);
    }
  }

  async function onSubmit({ reason }: ReasonValues) {
    setFormError(null);
    try {
      await change.mutateAsync({ action, reason, key: newIdempotencyKey() });
      close(false);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  return (
    <>
      <Button
        variant="link"
        className={danger ? "text-eosin-text" : undefined}
        onClick={() => setOpen(true)}
      >
        {label}
      </Button>
      <Modal open={open} onOpenChange={close} title={title} description={description}>
        <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
          <FormError message={formError} />
          <Field label="Reason" hint="Kept in the audit log." error={errors.reason?.message}>
            <Textarea rows={3} {...register("reason")} />
          </Field>
          <div className="flex items-center gap-6">
            <Button type="submit" size="lg" pending={isSubmitting} pendingLabel={pendingLabel}>
              {verb}
            </Button>
            <Button variant="link" onClick={() => close(false)}>
              Keep as is
            </Button>
          </div>
        </form>
      </Modal>
    </>
  );
}

/** They come back: a fresh start, with a new set-password link shown once. */
function Reactivate({ lab, member }: { lab: string; member: Member }) {
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState<string | null | undefined>(undefined);
  const reactivate = useReactivateStaff(lab, member.id);
  const [formError, setFormError] = useState<string | null>(null);
  const name = firstName(member.full_name);
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors, isSubmitting },
  } = useForm<ReasonValues>({
    resolver: zodResolver(reasonSchema),
    mode: "onSubmit",
    defaultValues: { reason: "" },
  });

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      reset();
      setUrl(undefined);
      setFormError(null);
    }
  }

  async function onSubmit({ reason }: ReasonValues) {
    setFormError(null);
    try {
      const result = await reactivate.mutateAsync({ reason, key: newIdempotencyKey() });
      setUrl(result.invite_url);
    } catch (error) {
      setFormError(toApiError(error).message);
    }
  }

  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Reactivate {name}
      </Button>
      {url === undefined ? (
        <Modal
          open={open}
          onOpenChange={close}
          title={`Reactivate ${name}?`}
          description={`A fresh start: ${name} gets a new link to choose a password, and sets up two-step sign-in again if their role needs it. Their old password and phone don't come back.`}
        >
          <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
            <FormError message={formError} />
            <Field label="Reason" hint="Kept in the audit log." error={errors.reason?.message}>
              <Textarea rows={3} {...register("reason")} />
            </Field>
            <div className="flex items-center gap-6">
              <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Reactivating…">
                Reactivate
              </Button>
              <Button variant="link" onClick={() => close(false)}>
                Keep as is
              </Button>
            </div>
          </form>
        </Modal>
      ) : (
        <Modal
          open={open}
          onOpenChange={close}
          title={`${name} can come back`}
          description="Send this link yourself. It works once, expires in 72 hours, and is shown only now."
        >
          <div className="flex flex-col gap-6">
            {url ? (
              <OneTimeLink url={url} label="Invite link" />
            ) : (
              <p className="text-body text-ink-secondary">
                This was done by an earlier attempt. Make a new link from this profile.
              </p>
            )}
            <Button variant="link" className="self-start" onClick={() => close(false)}>
              Done
            </Button>
          </div>
        </Modal>
      )}
    </>
  );
}

/** A fresh link for someone who hasn't set a password yet; the old one stops working. */
function NewInviteLink({ lab, member }: { lab: string; member: Member }) {
  const make = useNewStaffInviteLink(lab, member.id);
  const [open, setOpen] = useState(false);
  const [url, setUrl] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const name = firstName(member.full_name);

  async function create() {
    setError(null);
    try {
      const result = await make.mutateAsync({ key: newIdempotencyKey() });
      setUrl(result.invite_url);
      setOpen(true);
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <>
      <Button
        variant="link"
        pending={make.isPending}
        pendingLabel="Making a link…"
        onClick={() => void create()}
      >
        Make a new invite link
      </Button>
      {error && <FormError message={error} />}
      <Modal
        open={open}
        onOpenChange={(next) => {
          setOpen(next);
          if (!next) setUrl(null);
        }}
        title={`New invite link for ${name}`}
        description="The previous link no longer works. This one works once, expires in 72 hours, and is shown only now."
      >
        <div className="flex flex-col gap-6">
          {url && <OneTimeLink url={url} label="Invite link" />}
          <Button variant="link" className="self-start" onClick={() => setOpen(false)}>
            Done
          </Button>
        </div>
      </Modal>
    </>
  );
}

function ProfileSkeleton() {
  return (
    <SkeletonGroup label="Loading profile">
      <div className="flex max-w-4xl flex-col gap-8">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-5 w-40" />
        <div className="grid gap-6 sm:grid-cols-2">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} className="h-12 w-full" />
          ))}
        </div>
      </div>
    </SkeletonGroup>
  );
}
