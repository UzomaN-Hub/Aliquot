import type { Metadata } from "next";
import { Suspense } from "react";

import { StaffMember } from "@/features/staff/components/staff-member";

export const metadata: Metadata = { title: "Staff member" };

/** PAGES.md 28. The id is runtime data (Cache Components): resolved behind Suspense. */
export default function StaffMemberPage({ params }: PageProps<"/l/[lab]/staff/[id]">) {
  return (
    <Suspense>
      {params.then(({ id }) => (
        <StaffMember id={id} />
      ))}
    </Suspense>
  );
}
