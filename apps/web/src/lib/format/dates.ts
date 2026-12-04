/** "25 Nov 2026" in the given timezone (default: the device's). */
export function formatDate(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone,
  }).format(new Date(iso));
}

/** "27 Nov 2026, 14:05" in the given timezone (default: the device's), 24-hour clock. */
export function formatDateTime(iso: string, timeZone?: string): string {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(new Date(iso));
}

/**
 * A bench time: "09:30" when it falls on the lab's today, "3 Dec 23:42" otherwise
 * (worklist rows stay one line; a time from another day is never mistaken for today).
 */
export function formatBenchTime(iso: string, timeZone: string, now: Date = new Date()): string {
  const day = (date: Date) =>
    new Intl.DateTimeFormat("en-CA", { timeZone, dateStyle: "short" }).format(date);
  const when = new Date(iso);
  const time = new Intl.DateTimeFormat("en-GB", {
    hour: "2-digit",
    minute: "2-digit",
    hourCycle: "h23",
    timeZone,
  }).format(when);
  if (day(when) === day(now)) return time;
  const date = new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    timeZone,
  }).format(when);
  return `${date} ${time}`;
}
