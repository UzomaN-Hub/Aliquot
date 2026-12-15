"use client";

import Link from "next/link";

import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { formatKobo } from "@/lib/format/money";

import { useToday } from "../queries";
import { Figure, Figures } from "@/components/patterns/figures";

/** The Manager's day so far, from midnight in the lab's timezone (decision 054). */
export function TodayFigures({ lab }: { lab: string }) {
  const today = useToday(lab, true);

  return (
    <section aria-labelledby="today-heading" className="flex max-w-4xl flex-col gap-4">
      <div className="flex flex-col gap-1">
        <h2 id="today-heading" className="text-body-lg font-semibold">
          Today so far
        </h2>
        <p className="text-caption text-ink-muted">
          Since midnight. Updated every minute. For any period:{" "}
          <Link href={`/l/${lab}/statements`} className="underline underline-offset-4">
            lab statements
          </Link>
          .
        </p>
      </div>
      {today.isPending ? (
        <SkeletonGroup label="Loading today's figures">
          <Skeleton className="h-16 w-full" />
        </SkeletonGroup>
      ) : today.isError ? (
        <FormError message={today.error.message} />
      ) : (
        <Figures label="Today's figures">
          <Figure name="Requests" value={today.data.requests} />
          <Figure name="Samples received" value={today.data.received} />
          <Figure name="Results released" value={today.data.released} />
          <Figure name="Samples rejected" value={today.data.rejected} />
          <Figure name="Money taken" value={formatKobo(today.data.paid_kobo)} />
        </Figures>
      )}
    </section>
  );
}
