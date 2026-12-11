"use client";

import Link from "next/link";
import { useState } from "react";

import { Button } from "@/components/ui/button";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { toApiError } from "@/lib/api/client";
import { cn } from "@/lib/cn";
import { formatTat } from "@/lib/format/catalogue";
import { sectionLabels } from "@/lib/format/labels";
import { formatKobo } from "@/lib/format/money";
import { useSessionStore } from "@/stores/session";

import { newIdempotencyKey, useLoadDefaults, useTests } from "../queries";
import { Specimens } from "./specimens";
import type { TestSummary } from "../schemas";

/**
 * Test catalogue (PAGES.md 29): the lab's tests by section, with price and
 * turnaround. Empty at first: the Manager copies Aliquot's defaults in, then edits.
 */
export function CatalogueList() {
  const session = useSessionStore((state) => state.session);
  const lab = session?.lab.slug ?? "";
  const isManager = session?.user.roles.includes("manager") ?? false;
  const tests = useTests(lab);

  const all = tests.data ?? [];
  const unpriced = all.filter((t) => t.active && t.price_kobo === null).length;
  const sections = [...new Set(all.map((t) => t.section))];

  return (
    <div className="flex flex-col gap-10">
      <div className="flex flex-wrap items-end justify-between gap-6">
        <div className="flex flex-col gap-1">
          <p className="text-body text-ink-muted">{session?.lab.name}</p>
          <h1 className="text-display font-medium">
            {tests.isSuccess && all.length > 0
              ? `${all.length} ${all.length === 1 ? "test" : "tests"}`
              : "Test catalogue"}
          </h1>
          {unpriced > 0 && (
            <p className="font-semibold text-eosin-text">
              {unpriced} {unpriced === 1 ? "test has" : "tests have"} no price yet. Front desk can
              only request priced tests.
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-6">
          {sections.includes("microbiology") && (
            <Link
              href={`/l/${lab}/catalogue/microbiology`}
              className="text-body font-medium text-ink underline underline-offset-4"
            >
              Organisms and antibiotics
            </Link>
          )}
          {isManager && all.length > 0 && (
            <Button asChild>
              <Link href={`/l/${lab}/catalogue/new`}>Add a test</Link>
            </Button>
          )}
        </div>
      </div>

      {tests.isPending && <CatalogueSkeleton />}
      {tests.isError && (
        <div className="flex flex-col items-start gap-3">
          <FormError message={tests.error.message} />
          <Button variant="link" onClick={() => void tests.refetch()}>
            Try again
          </Button>
        </div>
      )}
      {tests.isSuccess && all.length === 0 && <Empty lab={lab} isManager={isManager} />}

      {sections.map((section) => (
        <section key={section} className="flex flex-col gap-3">
          <h2 className="text-title font-medium">{sectionLabels[section]}</h2>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse text-left text-body">
              <thead>
                <tr className="border-b border-hairline text-caption text-ink-muted">
                  <th scope="col" className="py-3 pr-6 font-normal">
                    Test
                  </th>
                  <th scope="col" className="py-3 pr-6 font-normal">
                    Specimen
                  </th>
                  <th scope="col" className="py-3 pr-6 font-normal">
                    Turnaround
                  </th>
                  <th scope="col" className="py-3 pr-6 font-normal">
                    Status
                  </th>
                  <th scope="col" className="py-3 text-right font-normal">
                    Price
                  </th>
                </tr>
              </thead>
              <tbody className="stagger">
                {all
                  .filter((t) => t.section === section)
                  .map((test) => (
                    <Row key={test.id} lab={lab} test={test} />
                  ))}
              </tbody>
            </table>
          </div>
        </section>
      ))}

      {tests.isSuccess && all.length > 0 && <Specimens lab={lab} isManager={isManager} />}
    </div>
  );
}

function Row({ lab, test }: { lab: string; test: TestSummary }) {
  return (
    <tr
      className={cn(
        "border-b border-hairline transition-colors hover:bg-hover",
        !test.active && "text-ink-muted",
      )}
    >
      <td className="py-3 pr-6">
        <Link
          href={`/l/${lab}/catalogue/${test.id}`}
          className="font-medium underline decoration-transparent underline-offset-4 hover:decoration-ink-faint"
        >
          {test.name}
        </Link>
        <span className="block font-mono text-caption text-ink-muted">{test.code}</span>
      </td>
      <td className="pr-6">{test.specimen}</td>
      <td className="pr-6">{formatTat(test.tat_minutes)}</td>
      <td className="pr-6">{test.active ? "Offered" : "Switched off"}</td>
      <td className="text-right font-mono">
        {test.price_kobo === null ? (
          <span className="font-sans font-semibold text-eosin-text">Not set</span>
        ) : (
          formatKobo(test.price_kobo)
        )}
      </td>
    </tr>
  );
}

/** No tests yet: the Manager starts from Aliquot's defaults (FLOWS §2.4). */
function Empty({ lab, isManager }: { lab: string; isManager: boolean }) {
  const load = useLoadDefaults(lab);
  const [error, setError] = useState<string | null>(null);

  async function start() {
    setError(null);
    try {
      await load.mutateAsync({ key: newIdempotencyKey() });
    } catch (failure) {
      setError(toApiError(failure).message);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col items-start gap-5 border-y border-hairline py-12">
      <p className="text-body-lg text-ink-secondary">
        {isManager
          ? "No tests yet. Start from Aliquot's default Chemical Pathology tests (E/U/Cr, LFT, lipid profile, FBS, RBS, uric acid), or add your own in any section. Then set your prices and check every reference range against your own analysers before reporting patients."
          : "No tests yet. Your lab manager sets up the catalogue."}
      </p>
      {isManager && (
        <div className="flex flex-wrap items-center gap-6">
          <Button
            pending={load.isPending}
            pendingLabel="Copying tests…"
            onClick={() => void start()}
          >
            Copy the default tests
          </Button>
          <Button variant="link" asChild>
            <Link href={`/l/${lab}/catalogue/new`}>Or add your own test</Link>
          </Button>
        </div>
      )}
      <FormError message={error} />
    </div>
  );
}

function CatalogueSkeleton() {
  return (
    <SkeletonGroup label="Loading the catalogue">
      <div className="flex flex-col">
        {Array.from({ length: 5 }, (_, i) => (
          <div key={i} className="flex h-14 items-center gap-6 border-b border-hairline">
            <Skeleton className="h-4 w-64" />
            <Skeleton className="h-4 w-24" />
            <Skeleton className="h-4 w-16" />
            <Skeleton className="ml-auto h-4 w-20" />
          </div>
        ))}
      </div>
    </SkeletonGroup>
  );
}
