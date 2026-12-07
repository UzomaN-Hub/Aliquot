import type { Metadata } from "next";

import { StainBackdrop } from "@/components/patterns/stain-backdrop";
import { ResultLinkPage } from "@/features/result-link/components/result-link-page";
import { serverConfig } from "@/lib/config";

export const metadata: Metadata = {
  title: "Your results",
  robots: { index: false, follow: false },
  referrer: "no-referrer",
};

/**
 * A patient's result link (PAGES 35-36, decision 043): `/r#<token>`. Public, no
 * sign-in; the token after # never reaches a server, so it can't be logged.
 */
export default function ResultLinkRoute() {
  return (
    <div className="relative isolate flex min-h-dvh flex-col">
      <StainBackdrop />
      <ResultLinkPage platformName={serverConfig.PLATFORM_NAME} />
    </div>
  );
}
