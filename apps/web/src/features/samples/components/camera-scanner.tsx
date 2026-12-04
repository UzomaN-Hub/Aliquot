"use client";

import type { IScannerControls } from "@zxing/browser";
import { useEffect, useRef, useState } from "react";

import { Button } from "@/components/ui/button";
import { FormError } from "@/components/ui/form-error";

/**
 * Camera scanning (STACK.md: @zxing/browser, decision 036). For phones and laptops
 * without a USB scanner. The library is loaded only when this opens (it's loaded with
 * next/dynamic by Reception), and the camera stops the moment a code is read or the
 * panel closes. Video never leaves the device: ZXing reads the picture in the browser.
 */
export default function CameraScanner({
  onCode,
  onClose,
}: {
  onCode: (code: string) => void;
  onClose: () => void;
}) {
  const video = useRef<HTMLVideoElement>(null);
  const [error, setError] = useState<string | null>(null);
  const found = useRef(onCode);
  useEffect(() => {
    found.current = onCode;
  });

  useEffect(() => {
    let controls: IScannerControls | null = null;
    let stopped = false;
    void (async () => {
      try {
        const { BrowserMultiFormatReader } = await import("@zxing/browser");
        const reader = new BrowserMultiFormatReader();
        if (stopped || !video.current) return;
        controls = await reader.decodeFromVideoDevice(undefined, video.current, (result, _, c) => {
          if (result) {
            c.stop();
            found.current(result.getText());
          }
        });
        if (stopped) controls.stop();
      } catch {
        setError(
          "The camera isn't available. Allow camera access in your browser, or type the barcode.",
        );
      }
    })();
    return () => {
      stopped = true;
      controls?.stop();
    };
  }, []);

  return (
    <section aria-label="Camera scanner" className="flex max-w-md flex-col gap-3">
      <FormError message={error} />
      <video
        ref={video}
        muted
        playsInline
        className="aspect-video w-full rounded-control border border-hairline bg-surface-raised object-cover"
      />
      <p className="text-caption text-ink-secondary">
        Hold the label flat, with the bars across the picture.
      </p>
      <Button variant="link" className="self-start" onClick={onClose}>
        Stop camera
      </Button>
    </section>
  );
}
