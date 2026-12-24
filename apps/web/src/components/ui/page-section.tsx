import type { ReactNode } from "react";

import { cn } from "@/lib/cn";

/**
 * One section of a long page (decision 071; Uzoma's review: "headings need to be
 * obvious, one may just scroll past it"). A clear heading (20 px semibold, the step
 * below a page's 36 px title), a hairline rule and room above it, so each section
 * starts visibly. `id` names the section for `OnThisPage` links.
 */
export function PageSection({
  id,
  title,
  description,
  className,
  children,
}: {
  id: string;
  title: ReactNode;
  description?: ReactNode;
  className?: string;
  children?: ReactNode;
}) {
  const headingId = `${id}-heading`;
  return (
    <section
      id={id}
      aria-labelledby={headingId}
      // scroll-mt: a jump link lands with the heading clear of the top bar.
      className={cn("flex scroll-mt-24 flex-col gap-4 border-t border-hairline pt-8", className)}
    >
      <div className="flex flex-col gap-1.5">
        <h2 id={headingId} className="text-title font-semibold text-ink">
          {title}
        </h2>
        {description && <p className="max-w-prose text-body text-ink-secondary">{description}</p>}
      </div>
      {children}
    </section>
  );
}

/**
 * "On this page": plain links to each section of a long page, so nothing is missed
 * and nobody has to scroll to find it. Text links, not pills (DESIGN.md rule 4).
 */
export function OnThisPage({ sections }: { sections: readonly { id: string; label: string }[] }) {
  return (
    <nav aria-label="On this page">
      <ul className="flex flex-wrap gap-x-5 gap-y-2 text-body">
        {sections.map((section) => (
          <li key={section.id}>
            <a
              href={`#${section.id}`}
              className="font-medium text-ink underline decoration-hairline underline-offset-4 transition-colors hover:decoration-ink focus-visible:decoration-ink"
            >
              {section.label}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
