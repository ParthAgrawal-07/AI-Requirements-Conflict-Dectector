// Dates in channels: a divider where the day changes, and a date on a message's time.

const sameDay = (a: Date, b: Date) =>
  a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();

/** The day a message belongs to as a divider label: "Today", "Yesterday", else "Mon 24 Nov 2026". */
export function dayLabel(iso: string, now: Date = new Date()): string {
  const day = new Date(iso);
  if (sameDay(day, now)) return "Today";
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(day, yesterday)) return "Yesterday";
  return day.toLocaleDateString([], { weekday: "short", day: "numeric", month: "short", year: "numeric" });
}

/** True when the message starts a new day: the first one, or one sent on another day than the previous. */
export function startsNewDay(iso: string, previousIso: string | undefined): boolean {
  return previousIso === undefined || !sameDay(new Date(iso), new Date(previousIso));
}

/** "14:05" today; "24 Nov, 14:05" on any other day; the full date and time for a tooltip. */
export function messageTime(iso: string, now: Date = new Date()): string {
  const at = new Date(iso);
  const clock = at.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  if (sameDay(at, now)) return clock;
  return `${at.toLocaleDateString([], { day: "numeric", month: "short" })}, ${clock}`;
}

export function fullDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], { dateStyle: "full", timeStyle: "short" });
}
