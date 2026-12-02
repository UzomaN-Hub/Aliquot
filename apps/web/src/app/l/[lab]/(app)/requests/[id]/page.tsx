import type { Metadata } from "next";
import { Suspense } from "react";

import { RequestDetail } from "@/features/requests/components/request-detail";

export const metadata: Metadata = { title: "Request" };

/** PAGES.md 16. The address carries only the request's id, never patient data. */
export default function RequestPage({ params }: PageProps<"/l/[lab]/requests/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <RequestDetail id={id} />
      ))}
    </Suspense>
  );
}
