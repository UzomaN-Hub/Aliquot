import type { Metadata } from "next";

import { StaffList } from "@/features/staff/components/staff-list";

export const metadata: Metadata = { title: "Staff" };

/** PAGES.md 27. Manager only: the API refuses others, and the page says so. */
export default function StaffPage() {
  return <StaffList />;
}
