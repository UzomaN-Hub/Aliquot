"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useRouter, useSearchParams } from "next/navigation";
import Link from "next/link";
import { Suspense, useState } from "react";
import { useForm } from "react-hook-form";

import { AuthLead, AuthNote, AuthTitle, SoonLink } from "@/components/patterns/auth-frame";
import { RecoveryCodesView } from "@/components/patterns/recovery-codes";
import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { FormError } from "@/components/ui/form-error";
import { PasswordInput } from "@/components/ui/password-input";
import { toApiError } from "@/lib/api/client";
import { announce } from "@/lib/auth/session-sync";
import { useSessionStore } from "@/stores/session";
import { IDLE_LIMIT_MINUTES } from "@/lib/auth/use-idle-timeout";

import { signIn, verifyCode, verifyRecoveryCode, type Verified } from "../api";
import {
  codeSchema,
  recoveryCodeSchema,
  signInSchema,
  type CodeOutput,
  type CodeValues,
  type RecoveryCodeOutput,
  type RecoveryCodeValues,
  type SignInValues,
  type TwoStep,
} from "../schemas";

type Stage =
  | { kind: "password" }
  | { kind: "code"; step: TwoStep }
  | { kind: "recovery"; step: TwoStep }
  | { kind: "codes"; codes: string[]; email: string }
  | { kind: "recovered"; left: number }
  | { kind: "opening" };

/**
 * Staff sign-in (FLOWS.md §10). Errors show on blur or submit, never while typing.
 * Wrong credentials: one message for every cause, the password is cleared and
 * focused, the email stays.
 *
 * Managers, Chief Scientists and anyone with two-step sign-in on go on to a code
 * step (decision 024). The first time, that step sets up the authenticator app and
 * then shows ten recovery codes once, before the lab opens.
 */
export function SignInForm({ lab, labName }: { lab: string; labName: string }) {
  const router = useRouter();
  const setSession = useSessionStore((state) => state.setSession);
  const [stage, setStage] = useState<Stage>({ kind: "password" });
  const [opening, setOpening] = useState(false);
  const [saved, setSaved] = useState(false);
  const restart = () => setStage({ kind: "password" });

  function open() {
    setOpening(true);
    // Unmount the form: the password, code or recovery codes must not stay in the
    // page React keeps in memory after it is left (decision 051).
    setStage({ kind: "opening" });
    const signedIn = useSessionStore.getState().session;
    // A tab still showing someone else's session reloads into this one (decision 030).
    if (signedIn) announce(`lab:${lab}`, { type: "signed-in", userId: signedIn.user.id });
    router.replace(`/l/${lab}/home`);
  }

  function onVerified({ session, recoveryCodes, recoveryCodesLeft }: Verified) {
    setSession(session);
    if (recoveryCodes) {
      setStage({ kind: "codes", codes: recoveryCodes, email: session.user.email });
    } else if (recoveryCodesLeft !== null) {
      setStage({ kind: "recovered", left: recoveryCodesLeft });
    } else {
      open();
    }
  }

  switch (stage.kind) {
    case "password":
      return (
        <PasswordStep
          lab={lab}
          labName={labName}
          onSignedIn={open}
          onTwoStep={(step) => setStage({ kind: "code", step })}
        />
      );
    case "code":
      return (
        <CodeStep
          lab={lab}
          labName={labName}
          step={stage.step}
          onVerified={onVerified}
          onRestart={restart}
          onRecover={() => setStage({ kind: "recovery", step: stage.step })}
        />
      );
    case "recovery":
      return (
        <RecoveryStep
          lab={lab}
          challenge={stage.step.challenge}
          onVerified={onVerified}
          onRestart={restart}
          onBack={() => setStage({ kind: "code", step: stage.step })}
        />
      );
    case "codes":
      return (
        <>
          <AuthTitle lead="Save your" accent="recovery codes" />
          <AuthLead>
            Two-step sign-in is on. If your phone is lost or broken, each of these codes signs you
            in once instead of the 6-digit code. They won&apos;t be shown again.
          </AuthLead>
          <div className="animate-rise [animation-delay:320ms]">
            <RecoveryCodesView
              codes={stage.codes}
              fileHeading={`${labName} recovery codes for ${stage.email}`}
              fileName={`${lab}-recovery-codes.txt`}
              saved={saved}
              onSaved={setSaved}
              onDone={open}
              doneLabel={`Continue to ${labName}`}
              donePending={opening}
              doneSize="xl"
            />
          </div>
        </>
      );
    case "opening":
      // Also what Back shows while still signed in: React keeps this page in memory.
      return (
        <>
          <AuthTitle lead="Opening" accent={`${labName}…`} />
          <AuthLead>
            <Link href={`/l/${lab}/home`} className="underline underline-offset-4">
              Go to {labName}
            </Link>
          </AuthLead>
        </>
      );
    case "recovered":
      return (
        <>
          <AuthTitle lead="Signed in with a" accent="recovery code" />
          <AuthLead>
            {stage.left === 0
              ? "That was your last recovery code. Ask your lab manager to reset two-step sign-in before you lose access again."
              : `You have ${stage.left} recovery ${stage.left === 1 ? "code" : "codes"} left. If your phone is gone for good, ask your lab manager to reset two-step sign-in.`}
          </AuthLead>
          <div className="animate-rise pt-2 [animation-delay:320ms]">
            <Button size="xl" pending={opening} pendingLabel="Opening…" onClick={open}>
              Continue to {labName}
            </Button>
          </div>
        </>
      );
  }
}

function PasswordStep({
  lab,
  labName,
  onSignedIn,
  onTwoStep,
}: {
  lab: string;
  labName: string;
  onSignedIn: () => void;
  onTwoStep: (step: TwoStep) => void;
}) {
  const setSession = useSessionStore((state) => state.setSession);
  const [formError, setFormError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState(false);

  const {
    register,
    handleSubmit,
    setError,
    setFocus,
    resetField,
    formState: { errors, isSubmitting },
  } = useForm<SignInValues>({
    resolver: zodResolver(signInSchema),
    mode: "onBlur",
    reValidateMode: "onBlur",
    defaultValues: { email: "", password: "" },
  });

  async function onSubmit(values: SignInValues) {
    setFormError(null);
    try {
      const result = await signIn(lab, values);
      if ("step" in result) {
        onTwoStep(result);
        return;
      }
      setSession(result);
      setRedirecting(true);
      onSignedIn();
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.field === "email" || apiError.field === "password") {
        setError(apiError.field, { message: apiError.message });
        setFocus(apiError.field);
        return;
      }
      setFormError(apiError.message);
      if (apiError.code === "invalid_credentials") {
        resetField("password");
        setFocus("password");
      }
    }
  }

  return (
    <>
      {/* Reads the address, which only exists in the browser: the rest of the page
          can still be prerendered (Cache Components). */}
      <Suspense fallback={null}>
        <SignedOutNotice />
      </Suspense>
      <AuthTitle lead="Welcome" accent="back" />
      <AuthLead>Sign in to {labName} with your work email.</AuthLead>
      <form
        noValidate
        onSubmit={handleSubmit(onSubmit)}
        className="stagger flex flex-col gap-7 [--stagger-start:320ms]"
      >
        <FormError message={formError} />
        <Field look="line" index={1} label="Email" error={errors.email?.message}>
          <Input
            size="lg"
            type="email"
            inputMode="email"
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            placeholder="Your work email"
            {...register("email")}
          />
        </Field>
        <Field look="line" index={2} label="Password" error={errors.password?.message}>
          <PasswordInput
            size="lg"
            autoComplete="current-password"
            placeholder="Your password"
            {...register("password")}
          />
        </Field>
        <div className="pt-2">
          <Button
            type="submit"
            size="xl"
            pending={isSubmitting || redirecting}
            pendingLabel="Signing in…"
          >
            Sign in
          </Button>
        </div>
      </form>
      <AuthNote note="Resetting by email arrives soon.">
        <SoonLink
          strong
          soon="Password reset"
          text="Resetting your password by email arrives very soon. Until then, ask your lab manager for help."
        >
          Forgot your password?
        </SoonLink>
      </AuthNote>
    </>
  );
}

function CodeStep({
  lab,
  labName,
  step,
  onVerified,
  onRestart,
  onRecover,
}: {
  lab: string;
  labName: string;
  step: TwoStep;
  onVerified: (verified: Verified) => void;
  onRestart: () => void;
  onRecover: () => void;
}) {
  const [formError, setFormError] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const {
    register,
    handleSubmit,
    resetField,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<CodeValues, unknown, CodeOutput>({
    resolver: zodResolver(codeSchema),
    mode: "onSubmit",
    defaultValues: { code: "" },
  });
  const setup = step.step === "setup" ? step.setup : null;

  async function onSubmit(values: CodeOutput) {
    setFormError(null);
    try {
      const verified = await verifyCode(lab, step.challenge, values.code);
      setDone(true);
      onVerified(verified);
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.code === "challenge_expired") {
        onRestart();
        return;
      }
      setFormError(apiError.message);
      resetField("code");
      setFocus("code");
    }
  }

  return (
    <>
      {setup ? (
        <AuthTitle lead="Set up" accent="two-step sign-in" />
      ) : (
        <AuthTitle lead="Enter your" accent="code" />
      )}
      <AuthLead>
        {setup
          ? `Your role at ${labName} needs a code from your phone as well as your password. Scan this with an authenticator app (Google Authenticator, Microsoft Authenticator, 1Password), then enter the 6-digit code it shows.`
          : `Open your authenticator app and enter the 6-digit code for ${labName}.`}
      </AuthLead>

      {setup && (
        <div className="mb-10 flex animate-rise flex-col items-start gap-5 [animation-delay:320ms] sm:flex-row sm:items-center sm:gap-8">
          {/* Our API's QR as an SVG data URI (checked by the schema); an image, never injected. */}
          {/* eslint-disable-next-line @next/next/no-img-element -- inline data: SVG, nothing for next/image to optimise */}
          <img
            src={setup.qr_image}
            alt={`QR code to add ${labName} to your authenticator app`}
            width={196}
            height={196}
            className="rounded-control border border-hairline"
          />
          <div>
            <p className="text-caption text-ink-muted">Can&apos;t scan? Enter this key instead:</p>
            <p
              data-testid="totp-key"
              className="font-mono text-body tracking-wide break-all select-all"
            >
              {setup.secret.match(/.{1,4}/g)?.join(" ")}
            </p>
          </div>
        </div>
      )}

      <form
        noValidate
        onSubmit={handleSubmit(onSubmit)}
        className="stagger flex flex-col gap-7 [--stagger-start:400ms]"
      >
        <FormError message={formError} />
        <Field look="line" label="6-digit code" error={errors.code?.message}>
          <Input
            size="lg"
            mono
            inputMode="numeric"
            autoComplete="one-time-code"
            maxLength={7}
            placeholder="000 000"
            className="tracking-[0.3em]"
            {...register("code")}
          />
        </Field>
        <div className="flex flex-col items-center gap-3 pt-2">
          <Button type="submit" size="xl" pending={isSubmitting || done} pendingLabel="Verifying…">
            {setup ? "Turn on and continue" : "Sign in"}
          </Button>
          {/* Recovery codes exist only once 2FA is on, so not while setting it up. */}
          {!setup && (
            <Button variant="link" onClick={onRecover}>
              Use a recovery code instead
            </Button>
          )}
          <Button variant="link" onClick={onRestart}>
            Use a different account
          </Button>
        </div>
      </form>
    </>
  );
}

function RecoveryStep({
  lab,
  challenge,
  onVerified,
  onRestart,
  onBack,
}: {
  lab: string;
  challenge: string;
  onVerified: (verified: Verified) => void;
  onRestart: () => void;
  onBack: () => void;
}) {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    resetField,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<RecoveryCodeValues, unknown, RecoveryCodeOutput>({
    resolver: zodResolver(recoveryCodeSchema),
    mode: "onSubmit",
    defaultValues: { recovery_code: "" },
  });

  async function onSubmit(values: RecoveryCodeOutput) {
    setFormError(null);
    try {
      onVerified(await verifyRecoveryCode(lab, challenge, values.recovery_code));
    } catch (error) {
      const apiError = toApiError(error);
      if (apiError.code === "challenge_expired") {
        onRestart();
        return;
      }
      setFormError(apiError.message);
      resetField("recovery_code");
      setFocus("recovery_code");
    }
  }

  return (
    <>
      <AuthTitle lead="Use a" accent="recovery code" />
      <AuthLead>
        Enter one of the recovery codes you saved when you turned on two-step sign-in. Each works
        once.
      </AuthLead>
      <form
        noValidate
        onSubmit={handleSubmit(onSubmit)}
        className="stagger flex flex-col gap-7 [--stagger-start:320ms]"
      >
        <FormError message={formError} />
        <Field look="line" label="Recovery code" error={errors.recovery_code?.message}>
          <Input
            size="lg"
            mono
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            maxLength={24}
            placeholder="XXXX-XXXX-XXXX-XXXX"
            className="tracking-[0.12em] uppercase placeholder:normal-case"
            {...register("recovery_code")}
          />
        </Field>
        <div className="flex flex-col items-center gap-3 pt-2">
          <Button type="submit" size="xl" pending={isSubmitting} pendingLabel="Checking…">
            Sign in
          </Button>
          <Button variant="link" onClick={onBack}>
            Use my authenticator app instead
          </Button>
        </div>
      </form>
    </>
  );
}

/** Why they're back at sign-in, when it wasn't their own click (decision 030). */
function SignedOutNotice() {
  const reason = useSearchParams().get("signed_out");
  const text: Record<string, string> = {
    idle: `You were signed out after ${IDLE_LIMIT_MINUTES} minutes without activity, to keep patient data safe on this computer.`,
    elsewhere: "You were signed out in another tab.",
    ended: "Your session has ended. Sign in again.",
  };
  if (!reason || !(reason in text)) return null;
  return (
    <Banner severity="info" className="mb-8">
      {text[reason]}
    </Banner>
  );
}
