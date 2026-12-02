"use client";

import { Banner } from "@/components/ui/banner";
import { Button } from "@/components/ui/button";

/**
 * The last minute before an idle sign-out (decision 030). Pinned to the top of the
 * screen, so it's seen whatever page is open; one clear way to stay.
 */
export function IdleWarning({
  secondsLeft,
  onStay,
}: {
  secondsLeft: number | null;
  onStay: () => void;
}) {
  if (secondsLeft === null) return null;
  return (
    <div className="fixed inset-x-0 top-20 z-40 mx-auto w-[min(92vw,720px)] animate-rise">
      <Banner
        severity="warning"
        action={
          <Button size="md" onClick={onStay}>
            Stay signed in
          </Button>
        }
      >
        Nothing has happened for a while. You&apos;ll be signed out in {secondsLeft}{" "}
        {secondsLeft === 1 ? "second" : "seconds"} to keep patient data safe on this computer.
      </Banner>
    </div>
  );
}
