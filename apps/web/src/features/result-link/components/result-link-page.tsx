"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { QueryClient, QueryClientProvider, useQuery } from "@tanstack/react-query";
import { useState, useSyncExternalStore } from "react";
import { useForm } from "react-hook-form";
import type { z } from "zod";

import { AuthFrame, AuthLead, AuthTitle } from "@/components/patterns/auth-frame";
import { Button } from "@/components/ui/button";
import { Field, Input } from "@/components/ui/field";
import { Flag, type ResultFlag } from "@/components/ui/flag";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";

import { checkLink, downloadPdf, openLink } from "../api";
import { digitsSchema, type LinkOpened, type LinkState, type PublicResult } from "../schemas";

type Digits = z.infer<typeof digitsSchema>;

/** The token lives after the # in the link: browsers never send it to a server. */
function readToken(): string {
  return window.location.hash.replace(/^#/, "");
}
const noSubscribe = () => () => {};

/**
 * PAGES 35-36 (FLOWS §7, decision 043): a patient opens the link from the lab, proves
 * it's theirs with the last 4 digits of their phone, and sees their results in the
 * lab's name, with the PDF to keep. Nothing about the patient shows before the digits.
 */
export function ResultLinkPage({ platformName }: { platformName: string }) {
  // A public page outside the signed-in app: its own query client, nothing shared.
  const [client] = useState(() => new QueryClient());
  return (
    <QueryClientProvider client={client}>
      <LinkScreens platformName={platformName} />
    </QueryClientProvider>
  );
}

function LinkScreens({ platformName }: { platformName: string }) {
  const token = useSyncExternalStore(noSubscribe, readToken, () => "");
  const state = useQuery({
    queryKey: ["result-link", token],
    queryFn: () => checkLink(token),
    enabled: token.length > 0,
    retry: false,
    staleTime: Infinity,
  });
  const [opened, setOpened] = useState<LinkOpened | null>(null);

  const lab = state.data?.lab;
  const help = lab?.phone ? (
    <span>
      Questions about your result? Call {lab.name} on {lab.phone}.
    </span>
  ) : (
    <span>Questions about your result? Contact the lab that tested you.</span>
  );

  if (opened) return <Results opened={opened} platformName={platformName} />;

  return (
    <AuthFrame
      brand={lab?.name ?? ""}
      cardLabel={lab ? `${lab.name} · results` : "Results"}
      tag="Your results"
      status="Secure results"
      help={help}
      credit={`Powered by ${platformName}`}
    >
      {token === "" || state.isError ? (
        <Problem
          title={["This link", "isn't valid"]}
          text="Open the whole link from the lab's message. If it still doesn't work, ask the lab to send a new one."
        />
      ) : state.isPending ? (
        <SkeletonGroup label="Checking your link">
          <div className="flex flex-col gap-6">
            <Skeleton className="h-14 w-3/4" />
            <Skeleton className="h-10 w-full" />
          </div>
        </SkeletonGroup>
      ) : state.data.state === "ready" ? (
        <DigitsForm token={token} labName={state.data.lab.name} onOpened={setOpened} />
      ) : (
        <StateProblem state={state.data} />
      )}
    </AuthFrame>
  );
}

function DigitsForm({
  token,
  labName,
  onOpened,
}: {
  token: string;
  labName: string;
  onOpened: (opened: LinkOpened) => void;
}) {
  const [formError, setFormError] = useState<string | null>(null);
  const {
    register,
    handleSubmit,
    resetField,
    setFocus,
    formState: { errors, isSubmitting },
  } = useForm<Digits>({ resolver: zodResolver(digitsSchema), defaultValues: { digits: "" } });

  async function onSubmit(values: Digits) {
    setFormError(null);
    try {
      onOpened(await openLink(token, values.digits));
    } catch (error) {
      setFormError(toApiError(error).message);
      resetField("digits");
      setFocus("digits");
    }
  }

  return (
    <>
      <AuthTitle lead="Your" accent="results" />
      <AuthLead>
        {labName} sent you this link. To keep your results private, enter the last 4 digits of the
        phone number you gave the lab.
      </AuthLead>
      <form noValidate onSubmit={handleSubmit(onSubmit)} className="flex flex-col gap-7">
        <FormError message={formError} />
        <Field
          look="line"
          index={1}
          label="Last 4 digits of your phone number"
          error={errors.digits?.message}
        >
          <Input
            size="lg"
            inputMode="numeric"
            autoComplete="off"
            maxLength={4}
            placeholder="e.g. 1234"
            className="font-mono tracking-label"
            {...register("digits")}
          />
        </Field>
        <div className="pt-2">
          <Button type="submit" size="xl" pending={isSubmitting} pendingLabel="Checking…">
            See my results
          </Button>
        </div>
      </form>
    </>
  );
}

function Problem({ title, text }: { title: [string, string]; text: string }) {
  return (
    <>
      <AuthTitle lead={title[0]} accent={title[1]} />
      <AuthLead>{text}</AuthLead>
    </>
  );
}

function StateProblem({ state }: { state: LinkState }) {
  const ask = state.lab.phone
    ? `Call ${state.lab.name} on ${state.lab.phone} for a new link.`
    : `Ask ${state.lab.name} for a new link.`;
  switch (state.state) {
    case "expired":
      return <Problem title={["This link has", "expired"]} text={`Links last 48 hours. ${ask}`} />;
    case "replaced":
      return (
        <Problem
          title={["A newer link", "replaced this one"]}
          text="Use the most recent message from the lab."
        />
      );
    case "blocked":
      return (
        <Problem
          title={["This link was", "stopped"]}
          text={`Too many wrong tries, so it no longer opens. ${ask}`}
        />
      );
    case "locked":
      return (
        <Problem
          title={["Please wait", "a little"]}
          text={`Too many wrong tries. Try again after ${
            state.locked_until ? formatDateTime(state.locked_until) : "30 minutes"
          }.`}
        />
      );
    default:
      return (
        <Problem
          title={["Results aren't", "available"]}
          text="This lab's results can't be opened right now. Contact the lab."
        />
      );
  }
}

function Results({ opened, platformName }: { opened: LinkOpened; platformName: string }) {
  const result: PublicResult = opened.result;
  const [downloading, setDownloading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function download() {
    setError(null);
    setDownloading(true);
    try {
      await downloadPdf(opened.grant);
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setDownloading(false);
    }
  }

  return (
    <div className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-8 px-5 py-8 text-body-lg sm:px-8 sm:py-12">
      <header className="flex flex-col gap-2 border-b-2 border-primary pb-4">
        <p className="font-serif text-figure leading-none tracking-headline sm:text-wordmark">
          {result.lab.name}
        </p>
        {result.lab_address && <p className="text-body text-ink-muted">{result.lab_address}</p>}
      </header>

      <section aria-labelledby="who" className="flex flex-col gap-1">
        <h1 id="who" className="font-serif text-figure font-normal">
          {result.section} results
        </h1>
        <p>
          {result.patient_name} · {result.sex} · {result.age}
        </p>
        <p className="text-body text-ink-muted">
          Sample <span className="font-mono">{result.barcode}</span>
          {result.released_at && ` · released ${formatDateTime(result.released_at)}`}
        </p>
      </section>

      {result.amended && (
        <p className="border-l-2 border-eosin pl-3 text-body">
          These results were amended after release. Changed values show what they replace.
        </p>
      )}

      {result.tests.map((test) => (
        <section key={test.name} className="flex flex-col gap-2">
          <h2 className="text-body-lg font-semibold">{test.name}</h2>
          <ul className="flex flex-col divide-y divide-hairline border-y border-hairline">
            {test.rows.map((row) => (
              <li key={row.name} className="flex items-start justify-between gap-4 py-3">
                <div className="flex flex-col">
                  <span>
                    {row.name}
                    {row.calculated && (
                      <span className="ml-2 text-caption text-ink-muted">calculated</span>
                    )}
                  </span>
                  {row.range && (
                    <span className="text-caption text-ink-muted">Normal: {row.range}</span>
                  )}
                  {row.was && (
                    <span className="text-caption text-ink-muted">
                      {row.was.startsWith("Not calculated") ? row.was : `Amended, was ${row.was}`}
                    </span>
                  )}
                </div>
                <div className="flex items-baseline gap-2 text-right whitespace-nowrap">
                  <span className="font-mono font-semibold">{row.value}</span>
                  <span className="font-mono text-body text-ink-muted">{row.unit}</span>
                  {row.flag && <Flag flag={row.flag as ResultFlag} />}
                </div>
              </li>
            ))}
          </ul>
        </section>
      ))}

      {result.reasons.map((why) => (
        <p key={why} className="text-body text-ink-secondary">
          Reason for amendment: {why}
        </p>
      ))}

      <p className="text-body text-ink-secondary">
        H high · L low · CH and CL are critical values: the lab contacts your doctor about them.
        Your doctor will explain what these results mean for you.
      </p>

      <div className="flex flex-col items-start gap-3 border-t border-hairline pt-6">
        <FormError message={error} />
        {result.report_ready ? (
          <Button
            size="xl"
            pending={downloading}
            pendingLabel="Downloading…"
            onClick={() => void download()}
          >
            Download PDF
          </Button>
        ) : (
          <p className="text-body text-ink-muted">
            The PDF is still being prepared. Open the link again in a few minutes to download it.
          </p>
        )}
        <p className="text-caption text-ink-muted">
          For your privacy this page closes when you leave it. Powered by {platformName}.
        </p>
      </div>
    </div>
  );
}
