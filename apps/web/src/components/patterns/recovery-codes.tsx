"use client";

import { useState } from "react";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/choice";

/**
 * A new set of recovery codes, shown once (decisions 023, 024): copy or download,
 * then "Done" stays off until the person says they saved them. Used by the console's
 * My account and by lab sign-in when two-step sign-in is first turned on.
 */
export function RecoveryCodesView({
  codes,
  fileHeading,
  fileName,
  saved,
  onSaved,
  onDone,
  doneLabel = "Done",
  donePending = false,
  doneSize = "lg",
}: {
  codes: string[];
  /** First line of the downloaded file, e.g. "Console recovery codes for …". */
  fileHeading: string;
  fileName: string;
  saved: boolean;
  onSaved: (saved: boolean) => void;
  onDone: () => void;
  doneLabel?: string;
  donePending?: boolean;
  /** "xl" inside the sign-in card, where the primary action is the big pill. */
  doneSize?: "lg" | "xl";
}) {
  const [copied, setCopied] = useState(false);
  const text = codes.join("\n");

  async function copy() {
    await navigator.clipboard.writeText(text);
    setCopied(true);
  }

  function download() {
    const body = `${fileHeading}\nEach works once.\n\n${text}\n`;
    const url = URL.createObjectURL(new Blob([body], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url;
    link.download = fileName;
    link.click();
    URL.revokeObjectURL(url);
  }

  return (
    <div className="flex flex-col gap-6">
      <ol
        aria-label="Recovery codes"
        className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-control border border-hairline bg-surface px-4 py-3 font-mono text-body-lg select-all"
      >
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ol>
      <div className="flex flex-wrap items-center gap-6">
        <Button variant="link" onClick={() => void copy()}>
          {copied ? "Copied" : "Copy codes"}
        </Button>
        <Button variant="link" onClick={download}>
          Download as text
        </Button>
        <span role="status" className="text-body text-ink-secondary">
          {copied ? "The codes are on your clipboard." : ""}
        </span>
      </div>
      <Checkbox
        label="I've saved these codes somewhere safe"
        checked={saved}
        onChange={(event) => onSaved(event.target.checked)}
      />
      <div>
        <Button
          size={doneSize}
          disabled={!saved}
          pending={donePending}
          pendingLabel="Opening…"
          onClick={onDone}
        >
          {doneLabel}
        </Button>
      </div>
    </div>
  );
}
