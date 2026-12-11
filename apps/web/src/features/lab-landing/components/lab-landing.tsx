import Link from "next/link";
import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/cn";
import type { LabLanding } from "@/lib/tenancy/landing";

/**
 * A lab's public landing page (decision 055): who the lab is, in its own words, and
 * the way in for its staff. Three templates share the same parts; the Manager picks
 * one in Settings. Everything the lab wrote is shown as plain text, never as HTML.
 * Images are decorative (empty alt): the words carry the meaning.
 */
export function LabLandingPage({ lab, poweredBy }: { lab: LabLanding; poweredBy: string }) {
  const Template = { classic: Classic, split: Split, simple: Simple }[lab.template];
  return (
    <div className="flex min-h-dvh flex-col bg-surface text-ink">
      <Template lab={lab} />
      <Contact lab={lab} poweredBy={poweredBy} />
    </div>
  );
}

const background = (lab: LabLanding) =>
  lab.background_version ? `/api/v1/labs/${lab.slug}/background?v=${lab.background_version}` : null;

/** Picture full-bleed behind the words, darkened by the scrim; Prussian without one. */
function Classic({ lab }: { lab: LabLanding }) {
  const picture = background(lab);
  return (
    <>
      <header className="relative isolate flex min-h-[70dvh] flex-col bg-bar text-on-bar">
        {picture && (
          <>
            {/* eslint-disable-next-line @next/next/no-img-element -- lab upload, own cache key */}
            <img src={picture} alt="" className="absolute inset-0 -z-10 size-full object-cover" />
            <div aria-hidden="true" className="absolute inset-0 -z-10 bg-scrim" />
          </>
        )}
        <Brand lab={lab} onBar />
        <div className="mx-auto flex w-full max-w-6xl flex-1 flex-col justify-end gap-6 px-6 pb-16 sm:px-10">
          <Title lab={lab} />
          <Way in={lab} />
        </div>
      </header>
      <Parts lab={lab} layout="columns" />
    </>
  );
}

/** Words on the left, the picture on the right. */
function Split({ lab }: { lab: LabLanding }) {
  const picture = background(lab);
  return (
    <>
      <Brand lab={lab} />
      <header className="mx-auto grid w-full max-w-6xl gap-10 px-6 py-12 sm:px-10 lg:grid-cols-2 lg:items-center">
        <div className="flex flex-col gap-6">
          <Title lab={lab} />
          <Way in={lab} />
        </div>
        <div className="relative aspect-[4/3] overflow-hidden rounded-panel bg-bar">
          {picture && (
            // eslint-disable-next-line @next/next/no-img-element -- lab upload, own cache key
            <img src={picture} alt="" className="size-full object-cover" />
          )}
        </div>
      </header>
      <Parts lab={lab} layout="split" />
    </>
  );
}

/** A picture band on top, then one quiet column. */
function Simple({ lab }: { lab: LabLanding }) {
  const picture = background(lab);
  return (
    <>
      <div className="relative h-48 bg-bar sm:h-64">
        {picture && (
          // eslint-disable-next-line @next/next/no-img-element -- lab upload, own cache key
          <img src={picture} alt="" className="size-full object-cover" />
        )}
      </div>
      <header className="mx-auto flex w-full max-w-2xl flex-col items-start gap-6 px-6 pt-12">
        <Title lab={lab} />
        <Way in={lab} />
      </header>
      <Parts lab={lab} layout="column" />
    </>
  );
}

function Brand({ lab, onBar = false }: { lab: LabLanding; onBar?: boolean }) {
  return (
    <div className="mx-auto flex w-full max-w-6xl items-center gap-3 px-6 py-6 sm:px-10">
      {lab.logo_version && (
        // eslint-disable-next-line @next/next/no-img-element -- lab upload, own cache key
        <img
          src={`/api/v1/labs/${lab.slug}/logo?v=${lab.logo_version}`}
          alt=""
          className="h-10 w-auto rounded-control bg-surface p-1"
        />
      )}
      <span className={cn("font-serif text-title", onBar ? "text-on-bar" : "text-ink")}>
        {lab.name}
      </span>
    </div>
  );
}

function Title({ lab }: { lab: LabLanding }) {
  return (
    <div className="flex flex-col gap-3">
      <h1 className="max-w-3xl font-serif text-hero-sm leading-tight sm:text-hero">{lab.name}</h1>
      {lab.statement && <p className="max-w-2xl text-body-lg sm:text-title">{lab.statement}</p>}
    </div>
  );
}

/** The one primary action: staff sign in to their own portal. A suspended or closed
 *  lab says so instead (FLOWS.md §1). */
function Way({ in: lab }: { in: LabLanding }) {
  if (lab.status === "active") {
    return (
      <div>
        <Button asChild size="xl">
          <Link href={`/l/${lab.slug}/sign-in`}>Sign in</Link>
        </Button>
      </div>
    );
  }
  return (
    <p className="max-w-xl text-body-lg">
      {lab.status === "closed"
        ? `${lab.name} has closed. Its records are kept safely.`
        : `${lab.name} is unavailable right now. Please contact the lab.`}
    </p>
  );
}

function Parts({ lab, layout }: { lab: LabLanding; layout: "columns" | "split" | "column" }) {
  const parts: [string, string | null][] = [
    ["About us", lab.about],
    ["Our mission", lab.mission],
    ["Our vision", lab.vision],
  ];
  const shown = parts.filter((part): part is [string, string] => Boolean(part[1]));
  if (shown.length === 0) return null;
  return (
    <main
      className={cn(
        "mx-auto grid w-full gap-10 px-6 py-16 sm:px-10",
        layout === "column" ? "max-w-2xl" : "max-w-6xl",
        layout === "columns" && "md:grid-cols-3",
        layout === "split" && "md:grid-cols-2 [&>section:first-child]:md:col-span-2",
      )}
    >
      {shown.map(([title, text]) => (
        <Part key={title} title={title}>
          {text}
        </Part>
      ))}
    </main>
  );
}

function Part({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="flex flex-col gap-3">
      <h2 className="font-serif text-figure">{title}</h2>
      <p className="text-body-lg whitespace-pre-line text-ink-secondary">{children}</p>
    </section>
  );
}

function Contact({ lab, poweredBy }: { lab: LabLanding; poweredBy: string }) {
  const lines = [lab.address, lab.phone, lab.email].filter(Boolean);
  return (
    <footer className="mt-auto border-t border-hairline">
      <div className="mx-auto flex w-full max-w-6xl flex-wrap items-baseline justify-between gap-4 px-6 py-8 text-body text-ink-secondary sm:px-10">
        {lines.length > 0 ? (
          <address className="flex flex-wrap gap-x-8 gap-y-1 not-italic">
            {lines.map((line) => (
              <span key={line}>{line}</span>
            ))}
          </address>
        ) : (
          <span />
        )}
        <span className="text-caption text-ink-muted">{poweredBy}</span>
      </div>
    </footer>
  );
}
