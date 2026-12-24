"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import Link from "next/link";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";

import { OneTimeLink } from "@/components/patterns/one-time-link";
import { Button } from "@/components/ui/button";
import { EmptyState } from "@/components/ui/empty-state";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { formatDateTime } from "@/lib/format/dates";
import { firstName, roleLabels, sectionLabels } from "@/lib/format/labels";
import { useSessionStore } from "@/stores/session";

import { newIdempotencyKey, useAssignableSections, useInviteStaff, useStaff } from "../queries";
import {
  cleanAssignment,
  inviteStaffSchema,
  type InviteStaffValues,
  type StaffMember,
  type StaffWithLink,
} from "../schemas";
import { AccessFields } from "./access-fields";

export const statusText: Record<StaffMember["status"], string> = {
  active: "Active",
  invited: "Invited",
  deactivated: "Deactivated",
};

/** Staff (PAGES.md 27): everyone in the lab, their roles, state and last sign-in. */
export function StaffList() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const staff = useStaff(lab);
  const [inviting, setInviting] = useState(false);

  const people = staff.data ?? [];
  const current = people.filter((p) => p.status !== "deactivated").length;
  const pending = people.filter((p) => p.status === "invited").length;
  const forbidden = staff.isError && toApiError(staff.error).status === 403;

  if (forbidden) {
    return (
      <div className="flex flex-col items-start gap-3">
        <h1 className="text-display font-medium">Only a lab Manager can manage staff.</h1>
        <Button variant="link" asChild>
          <Link href={`/l/${lab}/home`}>Back to home</Link>
        </Button>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <p className="text-body text-ink-muted">{session?.lab.name}</p>
          <h1 className="text-display font-medium">
            {staff.isSuccess ? `${current} ${current === 1 ? "person" : "people"}` : "Staff"}
          </h1>
          {pending > 0 && (
            <p className="text-body text-ink-secondary">{pending} waiting to set a password</p>
          )}
        </div>
        <Button onClick={() => setInviting(true)}>Invite staff</Button>
      </div>

      {staff.isPending && <StaffSkeleton />}
      {staff.isError && (
        <div className="flex flex-col items-start gap-3">
          <FormError message={staff.error.message} />
          <Button variant="link" onClick={() => void staff.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {staff.isSuccess && people.length <= 1 && (
        <EmptyState
          message="Just you so far. Invite your scientists and front desk team to get started."
          action={
            <Button variant="link" onClick={() => setInviting(true)}>
              Invite the first person
            </Button>
          }
        />
      )}
      {staff.isSuccess && people.length > 0 && (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[760px] border-collapse text-left text-body">
            <thead>
              <tr className="border-b border-hairline text-caption text-ink-muted">
                <th scope="col" className="py-3 pr-6 font-normal">
                  Name
                </th>
                <th scope="col" className="py-3 pr-6 font-normal">
                  Role
                </th>
                <th scope="col" className="py-3 pr-6 font-normal">
                  Status
                </th>
                <th scope="col" className="py-3 pr-6 font-normal">
                  Two-step sign-in
                </th>
                <th scope="col" className="py-3 text-right font-normal">
                  Last sign-in
                </th>
              </tr>
            </thead>
            <tbody className="stagger">
              {people.map((person) => (
                <tr
                  key={person.id}
                  className="border-b border-hairline transition-colors hover:bg-hover"
                >
                  <td className="py-3 pr-6">
                    <Link
                      href={`/l/${lab}/staff/${person.id}`}
                      className="font-medium underline decoration-transparent underline-offset-4 hover:decoration-ink-faint"
                    >
                      {person.full_name}
                    </Link>
                    {person.id === session?.user.id && (
                      <span className="ml-2 text-ink-muted">(you)</span>
                    )}
                    <span className="block text-caption text-ink-muted">{person.email}</span>
                  </td>
                  <td className="py-3 pr-6">
                    {person.roles.map((role) => roleLabels[role]).join(", ")}
                    {person.sections.length > 0 && (
                      <span className="block text-caption text-ink-muted">
                        {person.sections.map((section) => sectionLabels[section]).join(", ")}
                      </span>
                    )}
                  </td>
                  <td className={cn("pr-6", person.status === "deactivated" && "text-ink-muted")}>
                    {statusText[person.status]}
                  </td>
                  <td className="pr-6">
                    {person.two_factor ? "On" : <span className="text-ink-muted">Not yet</span>}
                  </td>
                  <td className="text-right text-ink-secondary">
                    {person.last_login_at
                      ? formatDateTime(person.last_login_at, session?.lab.timezone)
                      : "Never"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <InviteDialog lab={lab} open={inviting} onOpenChange={setInviting} />
    </div>
  );
}

/** Name, email, roles and sections; then the set-password link, shown once. */
function InviteDialog({
  lab,
  open,
  onOpenChange,
}: {
  lab: string;
  open: boolean;
  onOpenChange: (open: boolean) => void;
}) {
  const invite = useInviteStaff(lab);
  const sections = useAssignableSections(lab);
  const [result, setResult] = useState<StaffWithLink | null>(null);
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    reset,
    setError,
    control,
    formState: { errors, isSubmitting },
  } = useForm<InviteStaffValues>({
    resolver: zodResolver(inviteStaffSchema),
    // Errors wait for the first submit: ticking a role would otherwise "leave" the
    // empty name field and complain before anyone typed.
    mode: "onSubmit",
    reValidateMode: "onChange",
    defaultValues: { full_name: "", email: "", roles: [], sections: [] },
  });

  const roles = useWatch({ control, name: "roles" });

  function close(next: boolean) {
    onOpenChange(next);
    if (!next) {
      reset();
      setResult(null);
      setFormError(null);
    }
  }

  async function onSubmit(values: InviteStaffValues) {
    setFormError(null);
    try {
      setResult(
        await invite.mutateAsync({ values: cleanAssignment(values), key: newIdempotencyKey() }),
      );
    } catch (error) {
      const apiError = toApiError(error);
      const field = apiError.field;
      if (field === "email" || field === "full_name" || field === "sections") {
        setError(field, { message: apiError.message });
      } else {
        setFormError(apiError.message);
      }
    }
  }

  if (result) {
    const name = firstName(result.member.full_name);
    return (
      <Modal
        open={open}
        onOpenChange={close}
        title={`${name} is invited`}
        description={
          result.invite_url
            ? `Send ${name} this link yourself (email arrives later). It works once, expires in 72 hours, and is shown only now. ${name} chooses a password, and sets up two-step sign-in first if their role needs it.`
            : "This invite was made by an earlier attempt, and its link was shown then. Make a new link from their profile."
        }
      >
        <div className="flex flex-col gap-6">
          {result.invite_url && <OneTimeLink url={result.invite_url} label="Invite link" />}
          <Button variant="link" className="self-start" onClick={() => close(false)}>
            Done
          </Button>
        </div>
      </Modal>
    );
  }

  return (
    <Modal
      open={open}
      onOpenChange={close}
      title="Invite staff"
      description="They get a link to choose a password. What they can see and do follows their roles and sections."
    >
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-6">
        <FormError message={formError} />
        <Field label="Full name" error={errors.full_name?.message}>
          <Input autoComplete="off" {...register("full_name")} />
        </Field>
        <Field label="Work email" error={errors.email?.message}>
          <Input type="email" autoComplete="off" spellCheck={false} {...register("email")} />
        </Field>
        <AccessFields
          register={register}
          errors={errors}
          roles={roles}
          available={sections.data ?? []}
        />
        <div className="flex items-center gap-6">
          <Button type="submit" size="lg" pending={isSubmitting} pendingLabel="Creating link…">
            Create invite link
          </Button>
          <Button variant="link" onClick={() => close(false)}>
            Cancel
          </Button>
        </div>
      </form>
    </Modal>
  );
}

function StaffSkeleton() {
  return (
    <SkeletonGroup label="Loading staff">
      <div className="flex flex-col">
        {Array.from({ length: 4 }, (_, i) => (
          <div key={i} className="flex h-14 items-center gap-6 border-b border-hairline">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-4 w-32" />
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-4 w-16" />
          </div>
        ))}
      </div>
    </SkeletonGroup>
  );
}
