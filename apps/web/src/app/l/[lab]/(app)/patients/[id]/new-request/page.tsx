import type { Metadata } from "next";
import { Suspense } from "react";

import { NewRequest } from "@/features/requests/components/new-request";

export const metadata: Metadata = { title: "New request" };

/** PAGES.md 15. Front Desk only (the API refuses others). */
export default function NewRequestPage({
  params,
}: PageProps<"/l/[lab]/patients/[id]/new-request">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <NewRequest patientId={id} />
      ))}
    </Suspense>
  );
}
