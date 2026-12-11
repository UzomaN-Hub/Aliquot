"use client";

import { EmptyState } from "@/components/ui/empty-state";
import { FormError } from "@/components/ui/form-error";
import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { sectionLabels } from "@/lib/format/labels";

import { useBenchHome } from "../queries";
import { Figure, Figures, GoTo } from "@/components/patterns/figures";

/**
 * Home for scientists and Chief Scientists (PAGES 9, decision 054): per section of
 * theirs, how much is waiting, late or STAT, and for Chief Scientists how much waits
 * for them to verify. Each section links to its worklist (and verification queue).
 */
export function BenchHome({ lab, chief }: { lab: string; chief: boolean }) {
  const bench = useBenchHome(lab, true);

  if (bench.isPending) {
    return (
      <SkeletonGroup label="Loading your sections">
        <Skeleton className="h-24 w-full max-w-3xl" />
      </SkeletonGroup>
    );
  }
  if (bench.isError) return <FormError message={bench.error.message} />;
  if (bench.data.sections.length === 0) {
    return (
      <EmptyState message="You aren't in a section yet. Ask your Manager to add you to one." />
    );
  }

  return (
    <div className="flex flex-col gap-10">
      {bench.data.sections.map((s) => (
        <section
          key={s.section}
          aria-labelledby={`bench-${s.section}`}
          className="flex max-w-4xl flex-col gap-4 border-t border-hairline pt-6"
        >
          <h2 id={`bench-${s.section}`} className="text-body-lg font-semibold">
            {sectionLabels[s.section]}
          </h2>
          <Figures label={`${sectionLabels[s.section]} figures`}>
            <Figure name="Waiting at the bench" value={s.waiting} />
            <Figure name="Overdue" value={s.overdue} alert={s.overdue > 0} />
            <Figure name="STAT" value={s.stat} />
            {chief && s.to_verify !== null && <Figure name="To verify" value={s.to_verify} />}
          </Figures>
          <div className="flex flex-wrap gap-x-8 gap-y-2">
            <GoTo href={`/l/${lab}/worklist?section=${s.section}`}>Open the worklist</GoTo>
            {chief && (
              <GoTo href={`/l/${lab}/verification?section=${s.section}`}>Open verification</GoTo>
            )}
          </div>
        </section>
      ))}
    </div>
  );
}
