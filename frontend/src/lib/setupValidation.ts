import type { DayHours, Interval } from "@/lib/types";

/** Validation for the setup screens. Mirrors the backend rules; the backend stays the authority. */

export const DAY_NAMES = [
  "Monday",
  "Tuesday",
  "Wednesday",
  "Thursday",
  "Friday",
  "Saturday",
  "Sunday",
] as const;

const TIME_RE = /^([01]\d|2[0-3]):[0-5]\d$/;
const E164_RE = /^\+[1-9]\d{7,14}$/;
const DATE_RE = /^\d{4}-\d{2}-\d{2}$/;

export const toMinutes = (time: string): number => {
  const [h, m] = time.split(":");
  return Number(h) * 60 + Number(m);
};

/** Turn what a person types into international format. A bare 10-digit number is treated as Indian. */
export function toE164(input: string): string {
  const cleaned = input.replace(/[\s\-().]/g, "");
  if (cleaned.startsWith("+")) return cleaned;
  if (/^\d{10}$/.test(cleaned)) return `+91${cleaned}`;
  if (/^91\d{10}$/.test(cleaned)) return `+${cleaned}`;
  if (/^0\d{10}$/.test(cleaned)) return `+91${cleaned.slice(1)}`;
  return cleaned;
}

export const isValidE164 = (value: string): boolean => E164_RE.test(value);

// ---------- Opening hours ----------
export function validateIntervals(intervals: Interval[], label: string): string | null {
  for (const item of intervals) {
    if (!TIME_RE.test(item.start) || !TIME_RE.test(item.end)) {
      return `${label}: enter both a start and an end time`;
    }
    if (toMinutes(item.end) <= toMinutes(item.start)) {
      return `${label}: the end time must be after the start time`;
    }
  }
  const sorted = [...intervals].sort((a, b) => toMinutes(a.start) - toMinutes(b.start));
  for (let i = 1; i < sorted.length; i++) {
    if (toMinutes(sorted[i].start) < toMinutes(sorted[i - 1].end)) {
      return `${label}: time ranges overlap`;
    }
  }
  return null;
}

/** Always 7 days, Monday first. Days the server did not send are closed. */
export function normalizeWeek(days: DayHours[]): DayHours[] {
  return DAY_NAMES.map((_, day) => {
    const found = days.find((d) => d.day === day);
    return found
      ? { ...found, intervals: found.intervals.map((i) => ({ ...i })) }
      : { day, is_open: false, intervals: [] };
  });
}

export function validateHours(week: DayHours[]): string | null {
  if (!week.some((d) => d.is_open)) return "Open at least one day";
  for (const day of week) {
    if (!day.is_open) continue;
    if (day.intervals.length === 0) {
      return `${DAY_NAMES[day.day]}: add opening hours or mark the day closed`;
    }
    const problem = validateIntervals(day.intervals, DAY_NAMES[day.day]);
    if (problem) return problem;
  }
  return null;
}

// ---------- Services ----------
export type ServiceDraft = {
  id?: string;
  name: string;
  description: string;
  duration: string; // minutes, as typed
  price: string; // rupees, as typed; empty = no price shown
};

export function validateService(service: ServiceDraft): string | null {
  const name = service.name.trim();
  if (!name) return "Enter a name";
  if (name.length > 100) return "Name is too long (100 characters at most)";
  const duration = Number(service.duration);
  if (!Number.isInteger(duration) || duration < 5 || duration > 480) {
    return "Duration must be a whole number from 5 to 480 minutes";
  }
  if (service.price.trim() !== "") {
    const price = Number(service.price);
    if (!Number.isFinite(price) || price < 0) return "Price must be 0 or more";
  }
  return null;
}

export function servicesToPayload(drafts: ServiceDraft[]) {
  return drafts.map((d) => ({
    ...(d.id ? { id: d.id } : {}),
    name: d.name.trim(),
    description: d.description.trim(),
    duration_minutes: Number(d.duration),
    price: d.price.trim() === "" ? null : Number(d.price),
    currency: "INR",
  }));
}

// ---------- Booking rules ----------
export type BookingNumbers = {
  advance_notice_hours: string;
  max_advance_days: string;
  buffer_minutes: string;
  max_bookings_per_slot: string;
};

const BOOKING_LIMITS: Record<keyof BookingNumbers, [label: string, min: number, max: number]> = {
  advance_notice_hours: ["Minimum notice (hours)", 0, 720],
  max_advance_days: ["Book up to (days ahead)", 1, 365],
  buffer_minutes: ["Buffer between appointments (minutes)", 0, 120],
  max_bookings_per_slot: ["Bookings per time slot", 1, 50],
};

export function validateBookingNumbers(values: BookingNumbers): string | null {
  for (const key of Object.keys(BOOKING_LIMITS) as (keyof BookingNumbers)[]) {
    const [label, min, max] = BOOKING_LIMITS[key];
    const n = Number(values[key]);
    if (values[key].trim() === "" || !Number.isInteger(n) || n < min || n > max) {
      return `${label}: enter a whole number from ${min} to ${max}`;
    }
  }
  return null;
}

export function validateHolidays(dates: string[]): string | null {
  const seen = new Set<string>();
  for (const value of dates) {
    if (!DATE_RE.test(value) || Number.isNaN(Date.parse(value))) {
      return "Pick a date for every holiday, or remove the empty row";
    }
    if (seen.has(value)) return `${value} is listed twice`;
    seen.add(value);
  }
  return null;
}
