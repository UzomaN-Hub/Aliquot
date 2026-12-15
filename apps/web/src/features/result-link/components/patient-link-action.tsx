"use client";

import { useState } from "react";

import { OneTimeLink } from "@/components/patterns/one-time-link";
import { Button } from "@/components/ui/button";
import { FormError } from "@/components/ui/form-error";
import { Modal } from "@/components/ui/modal";
import { toApiError } from "@/lib/api/client";
import { formatDateTime } from "@/lib/format/dates";
import { whatsappLink } from "@/lib/messaging/whatsapp";

import { createPatientLink } from "../api";
import type { PatientLink } from "../schemas";

/**
 * Front Desk or the Manager makes the patient's result link for a released container
 * (decision 043) and sends it to the patient's own phone. Until WhatsApp delivery
 * (Stage 10) they copy it; the link exists in full only here, once.
 */
export function PatientLinkAction({
  lab,
  sampleId,
  barcode,
  timezone,
  onMade,
}: {
  lab: string;
  sampleId: string;
  barcode: string;
  timezone: string;
  /** Told when a link is made, e.g. so Home shows "Link made" at once. */
  onMade?: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [link, setLink] = useState<PatientLink | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState(false);

  async function make() {
    setError(null);
    setPending(true);
    try {
      setLink(await createPatientLink(lab, sampleId, crypto.randomUUID()));
      onMade?.();
    } catch (failure) {
      setError(toApiError(failure).message);
    } finally {
      setPending(false);
    }
  }

  function close(next: boolean) {
    setOpen(next);
    if (!next) {
      setLink(null); // never kept on screen after closing
      setError(null);
    }
  }

  return (
    <>
      <Button variant="link" onClick={() => setOpen(true)}>
        Result link
      </Button>
      <Modal
        open={open}
        onOpenChange={close}
        title={`Result link for ${barcode}`}
        description="The patient opens it on their phone and enters the last 4 digits of their phone number. It lasts 48 hours. Making a new link stops the old one."
      >
        <div className="flex flex-col gap-4">
          <FormError message={error} />
          {link ? (
            <>
              <OneTimeLink url={link.url} label="Patient result link" />
              <p className="text-body text-ink-secondary">
                Send it only to the patient&apos;s own phone. It works until{" "}
                {formatDateTime(link.expires_at, timezone)}, and this is the only time it&apos;s
                shown.
              </p>
              {whatsappLink(link.phone, link.message) && (
                <div className="flex flex-col items-start gap-1">
                  {/* A new tab: the lab's own WhatsApp opens; Aliquot stays open. */}
                  <Button asChild size="lg">
                    <a
                      href={whatsappLink(link.phone, link.message) ?? undefined}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Send by WhatsApp
                    </a>
                  </Button>
                  <span className="text-caption text-ink-muted">
                    Opens your lab&apos;s WhatsApp with the message ready. Press send there.
                  </span>
                </div>
              )}
            </>
          ) : (
            <div>
              <Button
                size="lg"
                pending={pending}
                pendingLabel="Making…"
                onClick={() => void make()}
              >
                Make the link
              </Button>
            </div>
          )}
        </div>
      </Modal>
    </>
  );
}
