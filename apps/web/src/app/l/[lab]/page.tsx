import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { Suspense } from "react";

import { Skeleton, SkeletonGroup } from "@/components/ui/skeleton";
import { LabLandingPage } from "@/features/lab-landing/components/lab-landing";
import { serverConfig } from "@/lib/config";
import { getLabLanding } from "@/lib/tenancy/landing";

export async function generateMetadata({ params }: PageProps<"/l/[lab]">): Promise<Metadata> {
  const lab = await getLabLanding((await params).lab);
  if (!lab) return { title: "Lab not found" };
  return {
    title: { absolute: lab.name },
    description: lab.statement ?? `${lab.name}: laboratory services.`,
    // A lab's public page may be found by search; a suspended or closed one may not.
    robots: lab.status === "active" ? undefined : { index: false, follow: false },
  };
}

/** The lab's address is its public landing page (decision 055). Staff Home is /home. */
export default function LabLandingRoute({ params }: PageProps<"/l/[lab]">) {
  return (
    <Suspense fallback={<LandingSkeleton />}>
      {params.then(({ lab }) => (
        <Landing slug={lab} />
      ))}
    </Suspense>
  );
}

async function Landing({ slug }: { slug: string }) {
  const lab = await getLabLanding(slug);
  if (!lab) notFound();
  return <LabLandingPage lab={lab} poweredBy={`Powered by ${serverConfig.PLATFORM_NAME}`} />;
}

function LandingSkeleton() {
  return (
    <SkeletonGroup label="Loading the lab's page">
      <div className="flex min-h-dvh flex-col gap-6 p-10">
        <Skeleton className="h-10 w-56" />
        <Skeleton className="h-[50dvh] w-full" />
        <Skeleton className="h-6 w-2/3" />
      </div>
    </SkeletonGroup>
  );
}
