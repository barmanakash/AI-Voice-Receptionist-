/** Response shapes of the backend endpoints used so far (see backend/app/modules/*/schemas.py). */

export type Me = {
  user: { id: string; email: string; full_name: string };
  organization: { id: string; name: string };
  role: string;
  permissions: string[];
};

export type OnboardingStep = {
  key: string;
  title: string;
  status: "complete" | "skipped" | "pending";
};

export type Onboarding = {
  steps: OnboardingStep[];
  completed: number;
  total: number;
  percent: number;
  next_step: string | null;
  is_complete: boolean;
};

// ---------- Business ----------
export type Interval = { start: string; end: string }; // 24-hour "HH:MM"
export type DayHours = { day: number; is_open: boolean; intervals: Interval[] }; // 0 = Monday
export type Language = "en" | "hi";

export type Service = {
  id: string;
  name: string;
  description: string;
  duration_minutes: number;
  price: number | null;
  currency: string;
};

export type BookingRules = {
  advance_notice_hours: number;
  max_advance_days: number;
  buffer_minutes: number;
  max_bookings_per_slot: number;
  breaks: Interval[];
  holidays: string[]; // "YYYY-MM-DD"
  require_customer_phone: boolean;
  require_customer_email: boolean;
};

export type Business = {
  id: string;
  name: string;
  category: string | null;
  description: string;
  address: {
    line1: string;
    line2: string;
    city: string;
    state: string;
    postal_code: string;
    country: string;
  };
  contact: { phone: string | null; email: string | null; website: string | null };
  timezone: string;
  operating_hours: DayHours[];
  languages: Language[];
  primary_language: Language;
  services: Service[];
  booking_rules: BookingRules;
};

export type BusinessType = {
  key: string;
  label: string;
  appointment_label: string;
  default_personality: string;
  suggested_faq_topics: string[];
};

// ---------- Receptionist ----------
export type Personality = "professional" | "friendly" | "formal" | "helpful" | "conversational";
export type ReceptionistLanguage = "en" | "hi" | "auto";

export type Faq = { id?: string; question: string; answer: string };

export type Receptionist = {
  id: string;
  name: string;
  voice: string;
  language: ReceptionistLanguage;
  speaking_style: string;
  personality: Personality;
  welcome_message: string;
  faqs: Faq[];
  escalation_instructions: string;
  max_call_duration_seconds: number;
  fallback_response: string;
  transfer_phone: string | null;
  status: "active" | "inactive";
};

export type Preset = { key: string; description: string };
export type Greeting = { greeting: string; language: ReceptionistLanguage };

/** One turn of the text test conversation with the agent. */
export type Turn = { session_id: string; reply: string; ended: boolean; escalated: boolean };

// ---------- Calls (backend/app/modules/calls/service.py: view) ----------
export type CallStatus = "in_progress" | "completed" | "abandoned";

export type CallSummary = {
  id: string;
  status: CallStatus;
  started_at: string;
  ended_at: string;
  duration_seconds: number;
  channel: string; // "simulator" (test call) or the phone provider's name
  language: string;
  customer_number: string | null;
  business_number: string | null;
  provider_call_id: string | null;
  intent: string;
  actions: string[];
  summary: string;
  escalated: boolean;
  appointment_id: string | null;
};

export type TranscriptMessage = { role: "assistant" | "user"; content: string; at: string };
export type CallDetail = CallSummary & { transcript: TranscriptMessage[] };

// ---------- Analytics (backend/app/modules/analytics/service.py: overview) ----------
export type Analytics = {
  days: number;
  data_source: "simulator" | "mixed";
  truncated: boolean;
  total_calls: number;
  answered_calls: number;
  missed_calls: number | null; // null until real telephony can measure it
  average_duration_seconds: number;
  duration_seconds: { average: number; median: number; shortest: number; longest: number };
  usage_minutes: number;
  status_counts: Record<string, number>;
  intent_counts: Record<string, number>;
  language_counts: Record<string, number>;
  channel_counts: Record<string, number>;
  escalated_calls: number;
  appointments_booked: number;
  leads_generated: number;
  calls_by_day: Record<string, number>; // "YYYY-MM-DD" -> count, no gaps
  recent_calls: CallSummary[];
  receptionist_status: "active" | "inactive" | "not_set_up";
};

// ---------- Appointments ----------
export type Appointment = {
  id: string;
  start_at: string; // ISO with the business time zone offset
  service_name: string;
  duration_minutes: number;
  customer: { name: string; phone: string; email: string | null };
  status: "booked" | "cancelled";
  source: string;
};

// ---------- CRM ----------
export type LeadStatus = "new" | "contacted" | "interested" | "converted" | "lost";

export type Lead = {
  id: string;
  name: string;
  phone: string;
  email: string | null;
  interest: string | null;
  service_requested: string | null;
  source: string | null;
  status: LeadStatus;
  follow_up_date: string | null; // "YYYY-MM-DD"
  notes: string | null;
  created_at: string;
};

export type Customer = {
  id: string;
  name: string;
  phone: string;
  email: string | null;
  notes: string | null;
  tags: string[] | null;
  call_count: number | null;
  last_interaction: string | null;
};

// ---------- Knowledge base ----------
export type KnowledgeDocument = {
  id: string;
  filename: string;
  status: "processing" | "ready" | "failed";
  chunks: number;
  error: string | null;
  created_at: string;
};
export type KnowledgePassage = { text: string; source: string };

// ---------- Phone numbers ----------
export type PhoneNumber = { id: string; provider: string; number: string; created_at: string };
export type TelephonyStatus = {
  provider: string;
  real_calls_enabled: boolean;
  capabilities: Record<string, unknown> | null;
};

// ---------- Team ----------
export type Member = { user_id: string; email: string; full_name: string; role: string };

// ---------- Billing ----------
export type Billing = {
  plan: string;
  status: string;
  current_end: string | number | null;
  active: boolean;
  used_minutes: number;
  included_minutes: number;
  plans: Record<string, number>; // plan name -> included minutes
};

// ---------- Notifications ----------
export type NotificationPrefs = {
  alert_email: string | null;
  booking_messages: boolean;
  reminders: boolean;
  lead_alerts: boolean;
  call_summaries: boolean;
};

export type NotificationItem = {
  id: string;
  channel: string;
  to: string | null;
  subject: string | null;
  status: string;
  attempts: number | null;
  error: string | null;
  send_at: string | null;
};
