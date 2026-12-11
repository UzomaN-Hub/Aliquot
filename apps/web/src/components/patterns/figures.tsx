import Link from "next/link";
import type { ReactNode } from "react";

/** One row of counts: a number and what it counts, in words (DESIGN.md: never
 *  colour alone). `alert` marks a count that needs action now; it also says so. */
export function Figures({ children, label }: { children: ReactNode; label: string }) {
  return (
    <dl aria-label={label} className="flex flex-wrap gap-x-12 gap-y-4">
      {children}
    </dl>
  );
}

export function Figure({
  name,
  value,
  alert = false,
}: {
  name: string;
  value: string | number;
  alert?: boolean;
}) {
  return (
    <div className="flex flex-col-reverse">
      <dt className="text-caption text-ink-muted">{name}</dt>
      <dd className={`font-mono text-figure font-medium ${alert ? "text-eosin-text" : "text-ink"}`}>
        {value}
      </dd>
    </div>
  );
}

export function GoTo({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="text-body font-medium text-ink underline underline-offset-4 hover:text-ink-secondary"
    >
      {children}
    </Link>
  );
}
