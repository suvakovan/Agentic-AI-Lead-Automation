export type Classification = "Hot" | "Warm" | "Cold";

export interface SignalBreakdown {
  id: string;
  name: string;
  maximum: number;
  awarded: number;
  evidence: string | number | null;
  result: "awarded" | "not_eligible" | "missing";
  explanation: string;
  missing: boolean;
}

export interface LeadDecision {
  tier: Classification;
  points: number;
  confidence: number;
  confidence_band?: "High" | "Moderate" | "Low";
  breakdown?: SignalBreakdown[];
  reason: string;
  route: "invite" | "follow_up" | "park" | "review" | "opt_out";
  flag: string | null;
  questions: string[];
  missing_fields?: string[];
  review_required: boolean;
  rubric_version?: string;
}

export interface LeadSummary {
  id: number;
  source: "instagram" | "website" | "whatsapp";
  status: string;
  score: Classification;
  points: number;
  owner: string;
  updated: string;
  outcome: string | null;
  opted_out: boolean;
  review_status: string | null;
  need: string | null;
  flag: string | null;
  sends: number;
}

export interface LeadDetail {
  id: number;
  source: "instagram" | "website" | "whatsapp";
  status: string;
  score: Classification;
  points: number;
  confidence: number;
  reason: string;
  owner: string;
  created: string;
  updated: string;
  opted_out: boolean;
  preference: string | null;
  outcome: string | null;
  contact: {
    name?: string | null;
    email?: string | null;
    phone?: string | null;
    handle?: string | null;
  };
  fields: {
    need: string | null;
    budget_inr: number | null;
    timeline_days: number | null;
    role: string | null;
    company: string | null;
    location: string | null;
    intent: string;
    risk: string;
  };
  decision: LeadDecision;
  history: Array<{ id: number; at: string; step: string; detail: Record<string, unknown> }>;
  messages: Array<{ id: number; kind: string; body: string; state: string; attempts: number; created: string }>;
}

export interface AnalyticsSummary {
  total_leads: number;
  by_score: Record<string, number>;
  by_status: Record<string, number>;
  by_source: Record<string, number>;
  webhook_events: number;
  messages_logged: number;
  pending_reviews: number;
  unresolved_errors: number;
  opted_out: number;
}

export interface HandoverTicket {
  id: number;
  lead_id: number;
  conversation_id: number | null;
  workflow_thread_id: string | null;
  reason_code: string;
  reason_description: string;
  priority: "P0" | "P1" | "P2" | "P3";
  status: string;
  assigned_to: number | null;
  ai_classification: Classification | null;
  ai_score: number | null;
  ai_confidence: number | null;
  suggested_action: string | null;
  review_summary: string | null;
  created_at: string;
  due_at: string;
  version: number;
}

export interface SalesRep {
  id: number;
  full_name: string;
  email: string;
  role: "ADMIN" | "SALES_MANAGER" | "SALES_REP";
  department: string;
  expertise: string;
  availability_status: "AVAILABLE" | "BUSY" | "OFFLINE";
  maximum_active_leads: number;
  is_active: number;
}

export interface MeetingRecord {
  id: number;
  lead_id: number;
  booking_request_id: string;
  provider: string;
  execution_mode: string;
  title: string;
  start_at: string;
  end_at: string;
  timezone: string;
  status: string;
  calendar_event_ref: string | null;
  meeting_url: string | null;
}

export interface RuntimeSettings {
  app_name: string;
  app_env: string;
  mode: "offline" | "replay" | "live";
  provider: string;
  model: string;
  prompt_version: string;
  delivery_mode: string;
  calendar_mode: string;
  business_timezone: string;
  business_hours: string;
  meeting_duration_minutes: number;
  followup_reminder_hours: number;
  max_followup_reminders: number;
  rubric: {
    version: string;
    currency: string;
    minimum_budget: number;
    urgent_timeline_days: number;
    weights: Record<string, number>;
    thresholds: Record<string, number>;
  };
}
