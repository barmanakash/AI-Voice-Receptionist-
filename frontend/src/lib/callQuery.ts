/** Builds the /calls request from the filter form. Pure, covered by tests/format.test.ts. */

export type CallFilters = {
  q: string;
  status: string; // "" | in_progress | completed | abandoned
  intent: string;
  language: string;
  escalated: string; // "" | "yes" | "no"
  dateFrom: string; // YYYY-MM-DD, business time zone
  dateTo: string;
};

export const EMPTY_CALL_FILTERS: CallFilters = {
  q: "",
  status: "",
  intent: "",
  language: "",
  escalated: "",
  dateFrom: "",
  dateTo: "",
};

export function buildCallsPath(filters: CallFilters, page: number, pageSize: number): string {
  const params = new URLSearchParams();
  params.set("limit", String(pageSize));
  params.set("offset", String(page * pageSize));
  const q = filters.q.trim().slice(0, 100);
  if (q) params.set("q", q);
  if (filters.status) params.set("status", filters.status);
  if (filters.intent) params.set("intent", filters.intent);
  if (filters.language) params.set("language", filters.language);
  if (filters.escalated === "yes") params.set("escalated", "true");
  if (filters.escalated === "no") params.set("escalated", "false");
  if (filters.dateFrom) params.set("date_from", filters.dateFrom);
  if (filters.dateTo) params.set("date_to", filters.dateTo);
  return `/calls?${params.toString()}`;
}

export function dateRangeError(filters: CallFilters): string | null {
  if (filters.dateFrom && filters.dateTo && filters.dateFrom > filters.dateTo) {
    return "The start date must not be after the end date.";
  }
  return null;
}
