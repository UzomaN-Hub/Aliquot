/** How patient details read on screen. */

/** Today's date in the lab's timezone, as YYYY-MM-DD. */
export function labToday(timeZone: string, now: Date = new Date()): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone }).format(now); // en-CA gives YYYY-MM-DD
}

/** Age from a birth date, as people say it: "34 y", "6 mo", "10 d". */
export function formatAge(dateOfBirth: string, today: string): string {
  const [by, bm, bd] = dateOfBirth.split("-").map(Number) as [number, number, number];
  const [ty, tm, td] = today.split("-").map(Number) as [number, number, number];
  let months = (ty - by) * 12 + (tm - bm);
  if (td < bd) months -= 1;
  if (months >= 24) return `${Math.floor(months / 12)} y`;
  if (months >= 1) return `${months} mo`;
  const days = Math.round(
    (Date.UTC(ty, tm - 1, td) - Date.UTC(by, bm - 1, bd)) / (24 * 60 * 60 * 1000),
  );
  return `${days} d`;
}

/** "2348031234567" → "0803 123 4567"; other countries as "+44 …" digits. */
export function formatPhone(stored: string | null): string {
  if (!stored) return "";
  if (stored.startsWith("234") && stored.length === 13) {
    const local = `0${stored.slice(3)}`;
    return `${local.slice(0, 4)} ${local.slice(4, 7)} ${local.slice(7)}`;
  }
  return `+${stored}`;
}

export const sexLabels = { M: "Male", F: "Female" } as const;

export function fullName(patient: { surname: string; other_names: string }): string {
  return `${patient.surname.toUpperCase()}, ${patient.other_names}`;
}
