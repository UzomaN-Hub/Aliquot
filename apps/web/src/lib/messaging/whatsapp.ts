/**
 * WhatsApp's "click to chat" link (decision 061): opens the lab's OWN WhatsApp (app or
 * WhatsApp Web) on a chat with this number, with the message typed in, ready to send.
 * Nothing goes through Aliquot or Meta's paid API: the lab presses send itself.
 *
 * `phone` is digits with the country code (how Aliquot stores numbers), e.g.
 * 2348031234567. A number without one can't be addressed, so it gets no link.
 */
export function whatsappLink(phone: string | null, message: string): string | null {
  const digits = (phone ?? "").replace(/\D/g, "");
  if (digits.length < 8 || digits.startsWith("0")) return null;
  return `https://wa.me/${digits}?text=${encodeURIComponent(message)}`;
}

/** A phone call, for the one-tap "Call the doctor" on critical alerts. */
export function telLink(phone: string | null): string | null {
  const digits = (phone ?? "").replace(/\D/g, "");
  return digits.length >= 8 ? `tel:+${digits}` : null;
}
