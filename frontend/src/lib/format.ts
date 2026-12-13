/** Display helpers: durations, dates, labels. Pure functions, covered by tests/format.test.ts. */

export function formatDuration(totalSeconds: number): string {
  const s = Math.max(0, Math.round(totalSeconds));
  const hours = Math.floor(s / 3600);
  const minutes = Math.floor((s % 3600) / 60);
  const seconds = s % 60;
  if (hours > 0) return `${hours}h ${minutes}m`;
  if (minutes > 0) return `${minutes}m ${seconds}s`;
  return `${seconds}s`;
}

/** Date and time in the viewer's locale. Pass `timeZone` to show business-local time. */
export function formatDateTime(value: string | number | null | undefined, timeZone?: string): string {
  const date = toDate(value);
  if (!date) return "-";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short", timeZone }).format(date);
}

export function formatDate(value: string | number | null | undefined, timeZone?: string): string {
  const date = toDate(value);
  if (!date) return "-";
  return new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeZone }).format(date);
}

export function formatTime(value: string | number | null | undefined, timeZone?: string): string {
  const date = toDate(value);
  if (!date) return "-";
  return new Intl.DateTimeFormat(undefined, { timeStyle: "short", timeZone }).format(date);
}

/** Accepts ISO strings and Unix seconds (Razorpay sends seconds). */
export function toDate(value: string | number | null | undefined): Date | null {
  if (value === null || value === undefined || value === "") return null;
  const date = typeof value === "number" ? new Date(value * 1000) : new Date(value);
  return Number.isNaN(date.getTime()) ? null : date;
}

/** Today's calendar date ("YYYY-MM-DD") in a given time zone. */
export function todayIn(timeZone: string): string {
  return new Intl.DateTimeFormat("en-CA", { timeZone, year: "numeric", month: "2-digit", day: "2-digit" }).format(
    new Date(),
  );
}

export const INTENT_LABELS: Record<string, string> = {
  information: "Information",
  booking: "Booking",
  reschedule: "Reschedule",
  cancellation: "Cancellation",
  lead: "Lead captured",
  human_help: "Needs a person",
};

export const STATUS_LABELS: Record<string, string> = {
  in_progress: "In progress",
  completed: "Completed",
  abandoned: "Abandoned",
};

export const CHANNEL_LABELS: Record<string, string> = {
  simulator: "Test call",
  exotel: "Phone call",
};

export const LANGUAGE_LABELS: Record<string, string> = { en: "English", hi: "Hindi" };

/** A readable label for a backend value, falling back to "some_value" -> "some value". */
export function labelFor(labels: Record<string, string>, key: string | null | undefined): string {
  if (!key) return "-";
  return labels[key] ?? key.replace(/_/g, " ");
}
